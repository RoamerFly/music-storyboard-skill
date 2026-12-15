"""Partition complete shots under explicit user-supplied generation limits."""
import re


def limits(profile, max_clip_ms, plan):
    if profile is None:
        profile = {}
    if not isinstance(profile, dict):
        raise ValueError("生成限制须为 JSON 对象")
    cfg = dict(profile)
    keys = {"allowed_ms", "max_clip_ms", "max_chars", "max_events", "max_shots",
            "aspect_ratio", "max_images"}
    unknown = set(cfg)-keys
    if unknown:
        raise ValueError("未知生成限制字段 " + ", ".join(sorted(unknown)))
    for key in ("max_clip_ms", "max_chars", "max_events", "max_shots", "max_images"):
        if key in cfg and (type(cfg[key]) is not int or cfg[key] < (0 if key=="max_images" else 1)):
            raise ValueError(f"{key} 需要有效整数，只有 max_images 可为零")
    if max_clip_ms is not None:
        if type(max_clip_ms) is not int or max_clip_ms <= 0:
            raise ValueError("单段上限须为正整数毫秒")
        cfg["max_clip_ms"] = min(cfg.get("max_clip_ms",max_clip_ms),max_clip_ms)
    if "allowed_ms" in cfg:
        values = cfg["allowed_ms"]
        if not isinstance(values,list) or not values or any(type(n) is not int or n<=0 for n in values):
            raise ValueError("allowed_ms 需要非空的正整数毫秒数组")
        cfg["allowed_ms"] = sorted(set(values))
        cfg["max_clip_ms"] = min(max(values),cfg.get("max_clip_ms",max(values)))
        if min(values)>cfg["max_clip_ms"]:
            raise ValueError("允许时长与单段上限冲突")
    if "aspect_ratio" in cfg:
        ratio = cfg["aspect_ratio"]
        if not isinstance(ratio,str) or not re.fullmatch(r"[1-9]\d*:[1-9]\d*",ratio):
            raise ValueError("aspect_ratio 应为宽:高，例如 9:16")
        found = re.findall(r"(?<!\d)([1-9]\d*)\s*[:：]\s*([1-9]\d*)(?!\d)", plan["lock"])
        if {a+":"+b for a,b in found} != {ratio}:
            raise ValueError(f"请在 lock 中统一写明 {ratio}，并检查取景方向")
        w,h = map(int,ratio.split(":"))
        lock = plan["lock"]
        if (w>h and "竖屏" in lock) or (w<h and "横屏" in lock):
            raise ValueError(f"lock 的横竖屏描述与 {ratio} 冲突")
    if "max_images" in cfg:
        count = plan.get("reference_images")
        if type(count) is not int or count<0:
            raise ValueError("请在计划的 reference_images 声明每段实际提供给模型的参考图数量")
        if count>cfg["max_images"]:
            raise ValueError(f"计划使用 {count} 张参考图，最多 {cfg['max_images']} 张。请改写为可独立识别的造型说明")
    return cfg


def check_images(cfg, text, label):
    if cfg.get("max_images")==0 and re.search(r"参考图|如图|附图|(?<!构)图[一二三四五六七八九1-9]|reference image",text,re.I):
        raise ValueError(f"{label}仍要求参考图，请改为明确的外观描写")


def partition(shots, cfg, render):
    """Return (first, end, text) slices. A non-generatable prefix may join a later shot."""
    def group(a,b):
        text = render(a,b)
        check_images(cfg, text, f"第 {a+1}–{b} 镜")
        return a,b,text

    n = len(shots)
    maximum = cfg.get("max_clip_ms",shots[-1]["end"])
    allowed = cfg.get("allowed_ms")
    events = [0]
    issues = []
    for i,s in enumerate(shots,1):
        events.append(events[-1]+len(s["events"]))
        length = s["end"]-s["start"]
        if length>maximum:
            issues.append(f"第 {i} 镜超过 {maximum} 毫秒，请在动作收势处拆镜并补写新镜开场")
        elif cfg.get("max_shots")==1 and allowed and length not in allowed:
            issues.append(f"第 {i} 镜为 {length} 毫秒，允许时长为 {allowed}")
        if "max_events" in cfg and len(s["events"])>cfg["max_events"]:
            issues.append(f"第 {i} 镜有 {len(s['events'])} 个事件，超过 {cfg['max_events']} 个，请合并辅助动作")
        if "max_chars" in cfg and (cfg.get("max_shots")==1 or length==maximum):
            size = len(render(i-1,i))
            if size>cfg["max_chars"]:
                issues.append(f"第 {i} 镜有 {size} 字符，上限 {cfg['max_chars']}，请精简至少 {size-cfg['max_chars']} 个字符")
    if issues:
        raise ValueError("\n".join(issues))
    if maximum>=shots[-1]["end"] and not allowed and not {"max_chars","max_shots","max_events"} & cfg.keys():
        return [group(0,n)]

    # (part count, sum of squared durations, previous cut). Minimize count, then variance.
    dp = [(0,0,0)] + [None]*n
    over = {}
    for a in range(n):
        if dp[a] is None:
            continue
        for b in range(a+1,n+1):
            length = shots[b-1]["end"]-shots[a]["start"]
            if length>maximum or b-a>cfg.get("max_shots",n) or events[b]-events[a]>cfg.get("max_events",events[-1]):
                break
            if allowed and length not in allowed:
                continue
            if "max_chars" in cfg:
                size = len(render(a,b))
                if size>cfg["max_chars"]:
                    # With the same time origin each added shot contributes
                    # another scene and time range, even if duration rounds shorter.
                    over[a] = (b,size)
                    break
            count,cost,_ = dp[a]
            candidate = (count+1,cost+length**2,a)
            if dp[b] is None or candidate<dp[b]:
                dp[b] = candidate
    if dp[n] is None:
        a = max(i for i,v in enumerate(dp) if v is not None)
        if a in over:
            b,size = over[a]
            raise ValueError(f"第 {a+1}–{b} 镜生成文本有 {size} 字符，上限 {cfg['max_chars']}，请精简至少 {size-cfg['max_chars']} 个字符")
        raise ValueError(f"从第 {a+1} 镜（{shots[a]['start']} 毫秒）无法组合出允许时长 {allowed}，请调整镜头边界或每段镜头与事件上限")
    groups=[]
    while n:
        a = dp[n][2]
        groups.append(group(a,n))
        n = a
    return groups[::-1]
