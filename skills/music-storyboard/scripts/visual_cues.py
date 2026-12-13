"""Measure visible transitions on the edit frame grid, then re-measure the encoded cut."""
import json
import math
from pathlib import Path
import subprocess

from mix_video import framing
from subtitles import normalized


def region(coords):
    if (not isinstance(coords, list) or len(coords) != 4 or
            any(type(x) not in (int, float) or not 0 <= x <= 1 for x in coords)):
        raise ValueError("roi 需要四个 0 到 1 的坐标")
    x, y, right, bottom = coords
    if right <= x or bottom <= y:
        raise ValueError("roi 为空，请按左、上、右、下填写")
    return coords


def samples(path, stream, size, fps, fit, roi, first, end):
    # Decode from the start to keep the same time origin even on VFR material.
    x, y, right, bottom = region(roi)
    w, h = size
    l, t, r, b = [round(v*n/2)*2 for v, n in zip((x,y,right,bottom), (w,h,w,h))]
    if r-l < 2 or b-t < 2:
        raise ValueError("当前分辨率下 roi 过小")
    vf = (f"setpts=PTS-STARTPTS,fps={fps}:round=up,trim=start_frame={first}:end_frame={end},"
          f"setpts=PTS-STARTPTS,{framing(size,fit)},crop={r-l}:{b-t}:{l}:{t},scale=40:40:flags=area,format=rgb24")
    cmd = ["ffmpeg","-nostdin","-v","error","-i",str(path),"-map",f"0:{stream}",
           "-an","-vf",vf,"-fps_mode","passthrough","-f","rawvideo","pipe:1"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        try:
            while frame := proc.stdout.read(4800):
                if len(frame) != 4800:
                    raise ValueError(f"抽帧不完整 / {path.name}")
                yield frame
            if proc.wait():
                raise ValueError(f"画面读取失败 / {path.name}")
        finally:
            if proc.poll() is None:
                proc.kill()


def difference(a, b):
    return sum(abs(x-y) for x,y in zip(a,b))/len(a)


def levels(frames, rule):
    bounds = rule.get("rgb")
    prev = None
    if bounds is not None:
        (rl,gl,bl),(rh,gh,bh) = bounds
    for pixels in frames:
        if bounds is None:
            if prev is not None:
                yield difference(prev,pixels)/255
            prev = pixels
        else:
            px = iter(pixels)
            yield sum(rl<=r<=rh and gl<=g<=gh and bl<=b<=bh
                      for r,g,b in zip(px,px,px))/1600


def transitions(values, edge, threshold, hold):
    """Require sustained evidence on both sides. Reject an already-active first frame."""
    states = [x >= threshold for x in values]
    after = edge == "enter"
    return [k for k in range(hold,len(states)-hold+1)
            if states[k] == after and states[k-1] != after and
            all(v == after for v in states[k:k+hold]) and
            all(v != after for v in states[k-hold:k])]


def scan(path, stream, params, rule, first, end):
    frames = samples(path,stream,*params,rule["roi"],first,end)
    offset = first + int("rgb" not in rule)
    curve = list(levels(frames,rule))
    hold = rule.get("hold",2)
    indices = transitions(curve,rule["edge"],rule["threshold"],hold)
    return [i+offset for i in indices], [round(min(curve),4),round(max(curve),4)] if curve else []


def target(rule, words):
    if "ms" in rule:
        if "word" in rule or "occurrence" in rule:
            raise ValueError("动作目标只能选 ms 或 word")
        return rule["ms"], False
    token = rule.get("word")
    if not words or not isinstance(token,str) or not normalized(token):
        raise ValueError("请给动作填写 ms，或传入 --words 并指定 word")
    matches = []
    key = normalized(token)
    for line in words["lines"]:
        text = normalized(line["text"])
        matches.extend(w for i,w in enumerate(line["words"]) if text.startswith(key,i))
    nth = rule.get("occurrence",1)
    if (type(nth) is not int or not 1 <= nth <= len(matches) or
            len(matches)>1 and "occurrence" not in rule):
        raise ValueError(f"「{token}」共匹配 {len(matches)} 处，请核对词句和 occurrence 序号")
    mark = matches[nth-1]
    return mark["ms"], bool(mark.get("review"))


def validate(rule, sources):
    fields = {"id","file","name","ms","word","occurrence","window_ms","roi","rgb","threshold","edge","hold"}
    if not isinstance(rule,dict) or set(rule)-fields:
        raise ValueError("检查 detections 字段")
    idx = rule.get("id")
    if type(idx) is not int or not 1 <= idx <= len(sources):
        raise ValueError("动作素材编号无效")
    if "file" in rule and rule["file"] != sources[idx-1]["file"]:
        raise ValueError("动作素材编号与文件名不符")
    name = rule.get("name")
    if not isinstance(name,str) or not name.strip():
        raise ValueError("请为动作填写 name")
    span = rule.get("window_ms",[0,sources[idx-1]["duration_ms"]])
    if (not isinstance(span,list) or len(span)!=2 or any(type(n) is not int for n in span)
            or not 0 <= span[0] < span[1] <= sources[idx-1]["duration_ms"]):
        raise ValueError(f"{name} 的素材搜索区间越界")
    region(rule.get("roi"))
    if "rgb" in rule:
        rgb = rule["rgb"]
        if (not isinstance(rgb,list) or len(rgb)!=2 or
                any(not isinstance(c,list) or len(c)!=3 for c in rgb) or
                any(type(v) is not int or not 0<=v<=255 for c in rgb for v in c) or
                any(a>b for a,b in zip(*rgb))):
            raise ValueError(f"{name} 的 rgb 需要上下界两组三通道整数")
    hold = rule.get("hold",2)
    t = rule.get("threshold")
    if (rule.get("edge") not in ("enter","exit") or type(hold) is not int or hold<1
            or type(t) not in (float,int) or not 0<t<=1):
        raise ValueError(f"{name} 的 edge、hold 或 threshold 无效")
    return idx,span


def locate(rules, paths, sources, params, words, duration, sync):
    if not isinstance(rules,list):
        raise ValueError("detections 应为数组")
    fps = params[1]
    anchors,events = [],[]
    for rule in rules:
        idx,span = validate(rule,sources)
        if idx in sync:
            raise ValueError("自动移位只适用于剧情素材，主唱请使用 singers 校时")
        ms,review = target(rule,words)
        if type(ms) is not int or not 0<=ms<duration:
            raise ValueError("动作目标超出成片时间")
        first,end = (math.ceil(t*fps/1000) for t in span)
        hits,extent = scan(paths[idx-1],sources[idx-1]["stream"],params,rule,first,end)
        if len(hits)!=1:
            times = [round(n*1000/fps) for n in hits[:8]]
            raise ValueError(f"{rule['name']} 检出 {len(hits)} 个转折 {times} ms，信号范围 {extent}。"
                             "请复查画面、缩小 window_ms 或改用手工 anchors")
        frame = hits[0]
        event_ms = frame*1000/fps
        anchors.append(dict(ms=ms,id=idx,event_ms=event_ms))
        events.append(dict(rule=rule,file=sources[idx-1]["file"],source_frame=frame,source_ms=round(event_ms,3),
                           signal_range=extent,target_ms=ms,target_frame=round(ms*fps/1000),
                           word_review=review,status="planned"))
    return anchors,events


def verify(ready, paths, sources, params, shots, events, mouths,match_frame=None):
    video = ready/"混剪.mp4"
    size,fps,fit = params
    notes,checks = [],[]
    for event in events:
        n = event["target_frame"]
        shot = next(s for s in shots if s["start_frame"]<=n<s["end_frame"])
        rule = event["rule"]
        radius = max(round(fps*.35),rule.get("hold",2)+2)
        first = max(shot["start_frame"],n-radius)
        end = min(shot["end_frame"],n+radius+1)
        if event.get("method")=="reviewed_frame":
            # A nearby frame can look similar even if the reviewed frame was trimmed.
            included = (shot["id"]==rule["id"] and
                        shot["in_ms"]-.001<=event["source_ms"]<shot["out_ms"])
            hits = match_frame(video,paths,sources,params,event,first,end) if included else []
        else:
            hits,_ = scan(video,0,params,rule,first,end)
        event.update(output_candidates=hits,status="review")
        if len(hits)==1:
            measured = hits[0]*1000/fps
            event.update(output_frame=hits[0],output_ms=round(measured,3),
                         error_ms=round(measured-event["target_ms"],3))
            if abs(measured-event["target_ms"]) <= 1000/fps+1e-6:
                event["status"] = "matched"
        if event["status"]=="review":
            notes.append(f"{rule['name']} 成片转折缺失、多义或超过一帧，请复查")
    # Compare the actual encoded singer crop with the expected source at the same
    # musical time. Motion here can include face movement and is not phoneme sync.
    for shot in shots:
        idx = shot["id"]
        if idx not in mouths:
            continue
        roi = mouths[idx]
        a,b = shot["start_frame"],shot["end_frame"]
        src = round(shot["in_ms"]*fps/1000)
        left = samples(paths[idx-1],sources[idx-1]["stream"],size,fps,fit,roi,src,src+b-a)
        right = samples(video,0,size,fps,fit,roi,a,b)
        errors,motion = [],[]
        prev = None
        for ref,actual in zip(left,right):
            errors.append(difference(ref,actual))
            if prev is not None:
                motion.append(difference(actual,prev))
            prev = actual
        left.close()
        right.close()
        changed = sum(x>=1 for x in motion)
        ok = (len(errors)==b-a and max(errors,default=255)<12 and
              changed>=max(1,len(motion)*.05))
        checks.append(dict(id=idx,start_frame=a,end_frame=b,roi=roi,
                           compared_frames=len(errors),changed_pairs=changed,
                           max_rgb_mae=round(max(errors),3) if errors else None,
                           status="consistent" if ok else "review"))
        if not ok:
            notes.append(f"第 {a} 帧起主唱嘴部区域近似静止、采样不足或与源片有差异，请复查")
    return checks,notes


def evidence(ready,events,checks,shots,fps,rendered,vocal=None):
    data = dict(fps=fps,rendered=rendered,events=events,singer_regions=checks)
    if vocal:
        data["vocal_flags"] = vocal["flags"]
    if events and rendered:
        # One row per event in time order. Reuse a frame at a short shot boundary.
        ordered = sorted(events,key=lambda e:e["target_frame"])
        for page,offset in enumerate(range(0,len(events),8),1):
            rows = ordered[offset:offset+8]
            name = f"动作核验-{page:02}.jpg"
            frames = []
            for row,event in enumerate(rows,1):
                n = event["target_frame"]
                s = next(s for s in shots if s["start_frame"]<=n<s["end_frame"])
                step = max(1,round(fps*.125))
                group = [min(s["end_frame"]-1,max(s["start_frame"],n+j*step)) for j in range(-2,3)]
                event.update(sheet=name,row=row,sheet_frames=group)
                frames.extend(group)
            # Decode selected frames once. Assemble in requested order, including duplicates.
            unique = sorted(set(frames))
            select = "+".join(f"eq(n,{i})" for i in unique)
            vf = (f"select='{select}',scale=216:288:force_original_aspect_ratio=decrease,"
                  "pad=216:288:(ow-iw)/2:(oh-ih)/2,format=rgb24")
            raw = subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(ready/"混剪.mp4"),
                "-an","-vf",vf,"-fps_mode","passthrough","-f","rawvideo","pipe:1"])
            block = 216*288*3
            if len(raw)!=block*len(unique):
                raise ValueError("动作核验抽帧数量异常")
            tiles = {k:raw[i*block:(i+1)*block] for i,k in enumerate(unique)}
            subprocess.run(["ffmpeg","-v","error","-n","-f","rawvideo","-pixel_format","rgb24",
                "-video_size","216x288","-i","pipe:0","-vf",f"tile=5x{len(rows)}:padding=2",
                "-frames:v","1","-q:v","2",str(ready/name)],check=True,
                input=b"".join(tiles[i] for i in frames))
    payload = json.dumps(data,ensure_ascii=False,indent=2)
    (ready/"动作核验.json").write_text(payload,encoding="utf8")
    if rendered:
        template = Path(__file__).with_name("visual_review.html").read_text(encoding="utf8")
        html = template.replace("__REVIEW__",payload.replace("<",r"\u003c"))
        (ready/"动作复核.html").write_text(html,encoding="utf8")
