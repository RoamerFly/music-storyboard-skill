"""Bind host-reviewed visual events to source fingerprints and check exported frames."""
import json

from score import source_digest
import visual_cues


def read(folder,paths,fps,words,duration,sync):
    index = json.loads((folder/"index.json").read_text(encoding="utf-8-sig"))
    records = json.loads((folder/"events.json").read_text(encoding="utf-8-sig"))
    if (not isinstance(index,dict) or index.get("version")!=1 or index.get("fps")!=fps or
            len(index["sources"])!=len(paths) or not isinstance(records,list) or not records):
        raise ValueError("请检查事件索引版本、帧率、素材数量和 events.json")
    evidence = {}
    for idx,(src,path) in enumerate(zip(index["sources"],paths),1):
        if (src["id"]!=idx or src["file"]!=path.name or src["sha256"]!=source_digest(path)):
            raise ValueError(f"事件索引与素材 {idx} 不符，请重新索引并审看")
        evidence[idx] = {item["frame"]:item for item in src["frames"]}
    used = set()
    anchors,events,notes = [],[],[]
    for item in records:
        allowed = {"id","name","kind","status","frame","ms","word","occurrence","note"}
        if not isinstance(item,dict) or set(item)-allowed:
            raise ValueError("检查事件字段")
        idx,name,kind = item.get("id"),item.get("name"),item.get("kind")
        if (type(idx) is not int or idx not in evidence or not isinstance(name,str) or
                not name.strip() or kind not in ("action","expression","camera","scene")):
            raise ValueError("请核对事件素材编号、名称和类别")
        status = item.get("status")
        if status not in ("confirmed","missing","ambiguous"):
            raise ValueError(f"{name} 尚未确认状态")
        active = any(k in item for k in ("ms","word","occurrence"))
        if status!="confirmed":
            if active:
                raise ValueError(f"{name} 未确认，不能用于校时")
            reason = "未出现" if status=="missing" else "有歧义"
            notes.append(f"{name} {reason}，保留记录，未用于剪辑")
            continue
        frame = item.get("frame")
        src = index["sources"][idx-1]
        if (type(frame) is not int or not 0<=frame<src["frame_count"] or
                frame not in evidence[idx] or frame*1000/fps>=src["duration_ms"]):
            raise ValueError(f"{name} 缺少有效索引帧，请补充 --detail")
        if (idx,frame) in used:
            raise ValueError(f"{name} 重复使用同一事件帧")
        used.add((idx,frame))
        if not active:
            continue
        ms,review = visual_cues.target(item,words)
        if type(ms) is not int or not 0<=ms<duration:
            raise ValueError(f"{name} 超出成片时间")
        event_ms = frame*1000/fps
        n = round(ms*fps/1000)
        if idx in sync and not any(a<=n<b for a,b in sync[idx]["ranges"]):
            raise ValueError(f"{name} 不在主唱的保留时段")
        anchors.append(dict(ms=ms,id=idx,event_ms=event_ms))
        events.append(dict(rule=item,file=src["file"],sha256=src["sha256"],
                           source_frame=frame,source_ms=round(event_ms,3),method="reviewed_frame",
                           evidence=evidence[idx][frame],target_ms=ms,target_frame=n,
                           word_review=review,status="planned"))
    return anchors,events,notes,records


def match(video,paths,sources,params,event,first,end):
    """Find the reviewed image in the final encode. Identical holds stay ambiguous."""
    idx = event["rule"]["id"]-1
    frame = event["source_frame"]
    roi = [0,0,1,.78]  # ignore the usual subtitle strip
    refs = list(visual_cues.samples(paths[idx],sources[idx]["stream"],*params,roi,frame,frame+1))
    if not refs:
        raise ValueError("无法解码已确认的事件帧")
    candidates = visual_cues.samples(video,0,*params,roi,first,end)
    scores = sorted((visual_cues.difference(refs[0],pic),i)
                    for i,pic in enumerate(candidates,first))
    if not scores:
        return []
    best = scores[0][0]
    event["best_rgb_mae"] = round(best,4)
    return [i for error,i in scores if error<=best+.10 and error<8]
