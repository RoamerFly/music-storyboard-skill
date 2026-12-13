"""Frame slip edits bound to a specific plan and optional local Jianying drafts."""
import hashlib
import json
import math
from pathlib import Path

from mix_video import measure
from score import source_digest


def prepare(paths,audio,shots,sources,fps,allow_reuse,clips,changes,profiles,start=0):
    spec = dict(fps=fps,audio=source_digest(audio),start_ms=start,allow_reuse=allow_reuse,
                clips=clips,shots=shots,hashes=[source_digest(p) for p in paths])
    uid = hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
    if changes:
        doc = json.loads(changes.read_text(encoding="utf-8-sig"))
        offsets = doc.get("offset_frames")
        if (doc.get("base")!=uid or not isinstance(offsets,list) or len(offsets)!=len(shots)
                or any(type(x) is not int or abs(x)>10**8 for x in offsets)):
            raise ValueError("时间线版本、输入文件或帧偏移不匹配")
    else:
        offsets = [0]*len(shots)
    items = []
    seen = {}
    for s,n in zip(shots,offsets):
        idx = s["id"]
        a,b = s["in_ms"],s["out_ms"]
        low,high = next((lo,hi) for k,lo,hi,_ in clips if k==idx and lo<=a+.0001 and hi>=b-.0001)
        locked = s["role"]=="singer" or bool(s["anchors"])
        left = 0 if locked else math.ceil((low-a-.0001)*fps/1000)
        right = 0 if locked else math.floor((high-b+.0001)*fps/1000)
        if not left<=n<=right:
            raise ValueError("入点被锁定或超出允许范围")
        items.append(dict(**s,uri=paths[idx-1].as_uri(),low=left,high=right,offset=n,locked=locked))
        if n:
            s.update(in_ms=round(a+n*1000/fps,6),out_ms=round(b+n*1000/fps,6))
            s["motion"] = round(measure(profiles[idx],s["in_ms"],s["out_ms"])[0],3)
        s["reused"] = any(u<s["out_ms"]-.0001 and v>s["in_ms"]+.0001 for u,v in seen.get(idx,[]))
        if s["reused"] and not allow_reuse:
            raise ValueError("时间线修改造成重复画面")
        seen.setdefault(idx,[]).append((s["in_ms"],s["out_ms"]))
    return dict(base=uid,items=items,fps=fps,allow_reuse=allow_reuse)


def editor(ready,project):
    html = Path(__file__).with_name("timeline.html").read_text(encoding="utf8")
    data = json.dumps(project,ensure_ascii=False).replace("<",r"\u003c")
    (ready/"时间线.html").write_text(html.replace("__PROJECT__",data),encoding="utf8")


def draft(ready,paths,audio,record):
    import pyJianYingDraft as j
    name = "剪映草稿"
    width,height = record["size"]
    fps = record["fps"]
    folder = j.DraftFolder(str(ready.resolve()))
    script = folder.create_draft(name,width,height,fps)
    pic = script.append_track(j.TrackSpec(j.TrackType.video,"画面"))
    sound = script.append_track(j.TrackSpec(j.TrackType.audio,"主音乐"))
    media = [j.VideoMaterial(str(p.resolve())) for p in paths]
    for s in record["shots"]:
        src = media[s["id"]-1]
        lo,hi = (round(s[k]*1e6/fps) for k in ("start_frame","end_frame"))
        begin,end = (round(s[k]*1000) for k in ("in_ms","out_ms"))
        if end>src.duration+1000 or begin<0:
            raise ValueError("剪映素材时长与时间线不符")
        ratio = (src.width/src.height)/(width/height)
        scale = max(ratio,1/ratio) if record["fit"]=="cover" else 1.
        segment = j.VideoSegment(src,j.Timerange(lo,hi-lo),
            source_timerange=j.Timerange(begin,min(end,src.duration)-begin),volume=0.,
            clip_settings=j.ClipSettings(scale_x=scale,scale_y=scale))
        script.add_segment(segment,pic)
    music = j.AudioMaterial(str(audio.resolve()))
    start = record["source_start_ms"]*1000
    length = record["duration_ms"]*1000
    if start+length>music.duration+1000:
        raise ValueError("剪映音源时长不足")
    script.add_segment(j.AudioSegment(music,j.Timerange(0,length),
                       source_timerange=j.Timerange(start,min(length,music.duration-start))),sound)
    if (ready/"歌词字幕.srt").exists():
        script.import_srt(str(ready/"歌词字幕.srt"),"歌词")
    script.save()
    doc = json.loads((ready/name/"draft_content.json").read_text(encoding="utf-8-sig"))
    tracks = {r["type"]:r["segments"] for r in doc["tracks"]}
    if len(tracks["video"])!=len(record["shots"]) or len(tracks["audio"])!=1:
        raise ValueError("剪映草稿轨道数量异常")
    for row,s in zip(tracks["video"],record["shots"]):
        t = row["target_timerange"]
        if t["start"]!=round(s["start_frame"]*1e6/fps) or t["start"]+t["duration"]!=round(s["end_frame"]*1e6/fps):
            raise ValueError("剪映草稿切点异常")
    folder.load_template(name)
    record["draft"] = dict(name=name,tracks={k:len(v) for k,v in tracks.items()})
