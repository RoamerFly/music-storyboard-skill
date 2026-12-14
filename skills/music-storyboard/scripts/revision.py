"""Review visible framing and compare action timing across two versions of a plan."""
import re

STATIC = re.compile(r"(?<![先不])(?:固定机位|固定镜头|镜头固定|机位固定|机位锁定|锁死机位|全程定机)")
MOVE = re.compile(r"(?:镜头|摄影机|机位)(?:缓缓|慢慢|向前|向后|向左|向右|快速|逐渐|极缓地|轻轻)?"
                  r"(?:轻推|推近|前推|推进|跟移|横移|拉远|后退|环绕|升高|下降|绕行|跟随)")
SIZE = re.compile(r"胸像|胸部以上|半身|脸部特写|面部特写|眼部特写|全身|全景|大远景|远景|中景|近景|脚部特写")
FOOT = re.compile(r"鞋尖|鞋底|脚尖|双脚|脚跟|鞋跟|脚掌|脚下的水花")
DETAIL = re.compile(r"瞳孔|眼睫|睫毛|眼角的泪|下唇|唇形|嘴形|唇角")
TIGHT = {"胸像","胸部以上","半身","脸部特写","面部特写","眼部特写"}


def framing(lock, raw, shot):
    """Track explicit shot sizes only. A change of size can make a later action visible."""
    fixed = STATIC.search(lock) or STATIC.search(raw["scene"])
    size = None
    for text, ms in [(lock, shot["start"]), (raw["scene"], shot["start"]),
                     *((e["action"], e["ms"]) for e in shot["events"]),
                     (shot["ending"], shot["end"])]:
        if fixed and MOVE.search(text):
            yield "camera", ms, "固定机位与镜头移动并存。保留一种，或明确先固定再移动"
        sizes = SIZE.findall(text)
        if sizes:
            size = sizes[-1]
        if size in TIGHT and FOOT.search(text):
            yield "framing", ms, "当前构图可能看不到脚部。扩大取景或改用上身动作"
        if size in ("大远景", "远景", "脚部特写") and DETAIL.search(text):
            yield "framing", ms, "当前构图难看清面部细节。换近景或用轮廓表现"


def index_events(plan):
    by_ms, by_id = {}, {}
    for index, shot in enumerate(plan["shots"], 1):
        for event in shot["events"]:
            t = event["ms"]
            key = event.get("id")
            row = dict(shot=index, ms=t, action=event["action"], id=key)
            if key is not None:
                if not isinstance(key, str) or not key.strip() or key in by_id:
                    raise ValueError("动作 id 须为全片唯一的非空字符串")
                by_id[key] = row
            by_ms[t] = row
    return by_ms, by_id


def compare(previous, current, pins):
    """Follow explicit identities, even if another event now occupies the old time."""
    old, _ = index_events(previous)
    new, ids = index_events(current)
    changes = []
    targets = sorted(set(pins)) if pins else sorted(old)
    for ms in targets:
        before = old.get(ms)
        key = before and before["id"]
        after = ids.get(key) if key else new.get(ms)
        if not before:
            status = "no_baseline"
        elif not after:
            status = "missing"
        elif after["ms"] != ms:
            status = "moved"
        elif after["action"] == before["action"]:
            status = "unchanged"
        elif key:
            status = "reworded"
        else:
            status = "check_identity"
        changes.append(dict(target_ms=ms, status=status, before=before, after=after))
    return changes
