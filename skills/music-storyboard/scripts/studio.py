"""Unified local entry point. User-facing creative choices belong to the assistant."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import direct
import mix_video
import score


def save(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf8")


def media(base, value):
    if not isinstance(value,str) or not value.strip():
        raise ValueError("请提供可读取的素材路径")
    path = (base/value).resolve()
    if not path.is_file():
        raise ValueError(f"找不到素材 {value}")
    return str(path)


def init(spec, work):
    job = direct.read(spec)
    base = spec.resolve().parent
    allowed = {"mode","brief","audio","reference","start_ms","duration_ms","fps",
               "reference_start_ms","footage","cast","cut_frames","threshold","lrc","images"}
    if not isinstance(job,dict) or set(job)-allowed:
        raise ValueError("请检查任务字段")
    mode = job.get("mode")
    if mode not in ("music","adapt","match","montage"):
        raise ValueError("请选择 music、adapt、match 或 montage")
    direct.check_text(job,"brief")
    ref = mode in ("adapt","match")
    if not ref and any(k in job for k in ("reference","reference_start_ms","cut_frames","threshold")):
        raise ValueError("只有改编和复刻模式使用 MV 参考轨。仅提取音乐请填写 audio")
    if ref:
        job["reference"] = media(base,job.get("reference"))
    job["audio"] = media(base,job.get("audio",job.get("reference")))
    if "lrc" in job:
        job["lrc"] = media(base,job["lrc"])
    for key in ("footage","images"):
        if not isinstance(job.get(key,[]),list):
            raise ValueError(f"{key} 必须为数组")
        job[key] = [media(base,item) for item in job.get(key,[])]
    if mode=="montage":
        if len(set(job["footage"]))<2:
            raise ValueError("混剪需要至少两个不同的可剪视频")
        for i,p in enumerate(job["footage"],1):
            mix_video.video_info(Path(p),i)
    elif job["footage"]:
        raise ValueError("请勿将可剪视频混入分镜任务")
    if "cast" in job:
        import story_cast
        lib = Path(media(base,job["cast"]))
        job["cast"] = story_cast.library(lib)
    length = job.setdefault("duration_ms",15000)
    fps = job.setdefault("fps",24)
    start = job.setdefault("start_ms",0)
    offset = job.setdefault("reference_start_ms",start) if ref else 0
    if (any(type(t)!=int for t in (length,fps,start,offset)) or min(start,offset)<0
            or not 500<=length<=180000 or not 1<=fps<=120):
        raise ValueError("检查毫秒区间和整数帧率")
    if work.exists():
        raise ValueError("工作目录已存在，换一个目录保留原工程")
    work.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work.parent) as td:
        tmp = Path(td)/"project"
        track = score.analyze(Path(job["audio"]),tmp,start,length,
                              Path(job["lrc"]) if "lrc" in job else None,job["brief"],fps)
        if track["duration_ms"]!=length:
            raise ValueError("音源不足，请缩短时长或调整起点")
        job["audio_hash"] = track["source_sha256"]
        if ref:
            import mv_reference
            video = Path(job["reference"])
            job["reference_hash"] = score.source_digest(video)
            index = mv_reference.inspect(video,tmp/"frames",offset,length,fps,
                                         job.get("cut_frames"),job.get("threshold",32))
            save(tmp/"index.json",index)
            job["index_hash"] = score.source_digest(tmp/"index.json")
            save(tmp/"observations.json",[
                dict(id=s["id"],action="",direction="",camera="",beat_frame=s["peak_frame"])
                for s in index["shots"]])
        save(tmp/"project.json",job)
        tmp.rename(work)
    return work


def load(work):
    job = direct.read(work/"project.json")
    track = direct.read(work/"score.json")
    if (job["audio_hash"]!=track["source_sha256"] or
            any(job[k]!=track[t] for k,t in (("duration_ms","duration_ms"),
                                              ("fps","fps"),("start_ms","source_start_ms")))):
        raise ValueError("分析与任务不一致")
    return job,track


def mix(work,out,options):
    import montage
    job,_ = load(work)
    if job["mode"]!="montage":
        raise ValueError("请使用 montage 项目")
    if score.source_digest(Path(job["audio"]))!=job["audio_hash"]:
        raise ValueError("音源已经变化")
    args = [job["audio"],*job["footage"],"--start",str(job["start_ms"]),
            "--length",str(job["duration_ms"]),"--fps",str(job["fps"]),"--out",str(out)]
    if job.get("lrc"):
        args.extend(["--lrc",job["lrc"]])
    if (work/"lyrics-review.json").exists():
        args.extend(["--review",str(work)])
    if any(k.split("=")[0] in ("--start","--length","--fps","--out","--inspect","--full","--review")
           for k in options):
        raise ValueError("混剪起点、时长与帧率由项目决定")
    parsed = montage.parser().parse_args(args+options)
    if [str(p.resolve()) for p in parsed.videos]!=job["footage"]:
        raise ValueError("只允许项目中列出的可剪视频")
    return montage.run(parsed)


def cli():
    top = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    sub = top.add_subparsers(dest="cmd",required=True)
    new = sub.add_parser("init")
    new.add_argument("spec",type=Path)
    new.add_argument("work",type=Path)
    for name in ("mix","compile","assemble","review"):
        p = sub.add_parser(name,allow_abbrev=False)
        p.add_argument("work",type=Path)
        if name=="mix":
            p.add_argument("out",type=Path)
            p.add_argument("options",nargs=argparse.REMAINDER)
        elif name=="compile":
            p.add_argument("script",type=Path)
            p.add_argument("out",type=Path)
            p.add_argument("--lengths",help="allowed generation lengths in ms, separated by commas")
        elif name=="assemble":
            p.add_argument("package",type=Path)
            p.add_argument("takes",type=Path)
            p.add_argument("out",type=Path)
            p.add_argument("--size",default="1280x720")
            p.add_argument("--draft",action="store_true")
            p.add_argument("--editor",action="store_true")
            p.add_argument("--edits",type=Path)
        else:
            p.add_argument("packages",nargs="+",type=Path)
            p.add_argument("--out",type=Path,required=True)
    args = vars(top.parse_args())
    cmd = args.pop("cmd")
    if cmd=="init":
        return init(**args)
    if cmd=="mix":
        return mix(**args)
    if cmd=="compile":
        import story_cast
        return story_cast.compile_story(**args)
    import returns
    return (returns.assemble if cmd=="assemble" else returns.review)(**args)


if __name__=="__main__":
    try:
        print(cli())
    except (ValueError,KeyError,TypeError,IndexError,OSError,subprocess.CalledProcessError) as e:
        raise SystemExit(f"任务未完成 / {e}")
