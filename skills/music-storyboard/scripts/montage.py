"""Edit multiple local videos to a single song. All CLI times are milliseconds."""
import argparse
import csv
import json
import shutil
from pathlib import Path
import subprocess
import tempfile

import mix_plan
import mix_timing
import mix_video
import mv_text
import performance
import subtitles
import karaoke
import stems
import visual_cues
import semantic_events
import vocal_review
import continuity
import edit_project
from score import source_digest


def parser():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("audio",type=Path)
    p.add_argument("videos",nargs="+",type=Path,help="editable footage only, IDs start at 1")
    dest = p.add_mutually_exclusive_group(required=True)
    dest.add_argument("--out",type=Path,help="new output directory (versioned)")
    dest.add_argument("--inspect",type=Path,help="only create numbered contact sheets + catalog")
    p.add_argument("--start",type=int,default=0,help="source music offset")
    span = p.add_mutually_exclusive_group()
    span.add_argument("--length",type=int,help="default 15000")
    span.add_argument("--full",action="store_true",help="from start until the end of the track")
    p.add_argument("--fps",type=int,default=30)
    p.add_argument("--size",default="720x1280",help="even WIDTHxHEIGHT")
    p.add_argument("--fit",choices=["contain","cover"],default="contain")
    p.add_argument("--mode",choices=["rhythm","drums","lyrics","hybrid"],default="rhythm")
    p.add_argument("--match",action="store_true",help="also use semantic tags for shot selection")
    p.add_argument("--cuts",help="exact interior cuts, comma-separated ms, overrides detection")
    p.add_argument("--every",type=int,help="cut every N detected events")
    p.add_argument("--min-shot",type=int,default=350,help="minimum automatic shot length")
    p.add_argument("--bpm",type=float,help="fixed tempo for rhythm or hybrid")
    p.add_argument("--phase",type=int,help="first beat offset for explicit BPM")
    p.add_argument("--guide",type=Path,help="allowed spans, tags, themes, singer takes, anchors and visual detections")
    p.add_argument("--events",type=Path,help="directory containing index.json and reviewed events.json")
    p.add_argument("--check-vocals",type=Path,help="verified stem folder for cartoon singer review")
    p.add_argument("--singer-offset",help="single performance take: auto or video ms at clip zero")
    p.add_argument("--lrc",type=Path,help="source-relative timed lyrics")
    p.add_argument("--review",type=Path,help="folder containing lyrics-review.json")
    p.add_argument("--title",help="optional opening title")
    p.add_argument("--artist",help="optional opening credit")
    p.add_argument("--burn-lyrics",action="store_true",help="animate timed lines over the final video")
    p.add_argument("--words",type=Path,help="clip-relative words.json, add --burn-lyrics to animate")
    p.add_argument("--stems-dir",type=Path,help="detect drum cuts on the separated drum stem")
    p.add_argument("--no-srt",action="store_true",help="do not export a separate subtitle file")
    p.add_argument("--allow-reuse",action="store_true",help="allow overlapping source intervals")
    p.add_argument("--plan-only",action="store_true",help="skip video render")
    p.add_argument("--retime",action="store_true",help="fit story speed to multiple anchors, 0.5x to 2x")
    p.add_argument("--motion-match",action="store_true",help="prefer compatible movement and light at hard cuts")
    p.add_argument("--editor",action="store_true",help="local HTML slip editor, references original media paths")
    p.add_argument("--edits",type=Path,help="apply a matching editor export")
    p.add_argument("--draft",action="store_true",help="write an independent editable Jianying draft")
    return p


def validate(args):
    if args.plan_only and (args.editor or args.draft):
        raise ValueError("时间线播放器与剪映草稿需要正式渲染")
    if args.singer_offset is not None and len(args.videos)!=1:
        raise ValueError("多素材演唱请用 guide 的 singers 列表")
    if len({p.resolve() for p in args.videos})!=len(args.videos):
        raise ValueError("请勿重复传入同一个视频")
    for src in [args.audio,*args.videos]:
        if not src.is_file():
            raise ValueError(f"文件不可读 / {src.name}")
    size = tuple(map(int,args.size.lower().split("x")))
    if len(size)!=2 or not all(16<=n<=7680 and n%2==0 for n in size):
        raise ValueError("画幅需为偶数宽高，例如 720x1280")
    if not 1<=args.fps<=120 or args.min_shot<1:
        raise ValueError("检查帧率或最短镜头时长")
    if args.cuts is not None and any(v is not None for v in [args.every,args.bpm,args.phase]):
        raise ValueError("手动切点不能与拍数或 BPM 同时指定")
    if args.bpm is not None and (not 20<=args.bpm<=400 or args.mode not in ("rhythm","hybrid")):
        raise ValueError("BPM 仅适用于 rhythm 或 hybrid，范围 20–400")
    if args.phase is not None and (not args.bpm or args.phase<0):
        raise ValueError("--phase 需要同时提供 BPM 和非负首拍时间")
    if args.every is None:
        args.every = 2 if args.mode in ("rhythm","hybrid") else 1
    if args.every<1:
        raise ValueError("--every 必须是正整数")
    return size


def write_plan(ready,record,rows):
    (ready/"timeline.json").write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf-8")
    with (ready/"剪辑清单.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w = csv.writer(f)
        w.writerow(["素材编号","文件","成片入点ms","成片出点ms","素材入点ms","素材出点ms",
                    "起帧","结束帧(不含)","匹配标签","复用","速度","转场待核"])
        for s in record["shots"]:
            name = s["file"]
            if name.lstrip().startswith(("=","+","-","@")):
                name = "'"+name
            w.writerow([s["id"],name,s["start_ms"],s["end_ms"],round(s["in_ms"],3),
                        round(s["out_ms"],3),s["start_frame"],s["end_frame"],
                        " / ".join(s["matched"]),int(s["reused"]),s.get("speed",1),
                        int(s.get("transition",{}).get("review",False))])
    subtitles.write_srt(ready/"歌词字幕.srt",rows)


def run(args):
    size = validate(args)
    paths = [p.resolve() for p in args.videos]
    sources = [mix_video.video_info(path,i) for i,path in enumerate(paths,1)]
    if args.inspect:
        mix_video.inspect(paths,sources,args.inspect.resolve())
        return args.inspect
    if not args.out.name or args.out.name=="..":
        raise ValueError("请指定独立输出目录")
    semantic = args.match or args.mode in ("lyrics","hybrid")
    guide = json.loads(args.guide.read_text(encoding="utf-8-sig")) if args.guide else {}
    if not isinstance(guide,dict):
        raise ValueError("guide 必须是 JSON 对象")
    singers = guide.pop("singers",[])
    rules = guide.pop("detections",[])
    mouths = {}
    if not isinstance(singers,list):
        raise ValueError("singers 应为数组")
    for take in singers:
        if isinstance(take,dict) and "mouth_roi" in take:
            mouths[take["id"]] = visual_cues.region(take.pop("mouth_roi"))
    if args.singer_offset is not None:
        if singers:
            raise ValueError("请勿重复指定歌手镜头")
        singers = [{"id":1}]
        if args.singer_offset!="auto":
            singers[0]["offset_ms"] = int(args.singer_offset)
    if len(paths)<2 and not singers:
        raise ValueError("混剪请提供两个以上视频，单机位演唱请指定 --singer-offset")
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent,prefix=".mix-") as td:
        tmp = Path(td)
        wav = tmp/"music.wav"
        s = mix_timing.prepare(args,wav)
        duration = s["duration_ms"]
        review = subtitles.read_review(args.review,s) if args.review else {}
        if args.review and not review:
            raise ValueError("未找到歌词核对记录")
        if "source_sha256" in review and review["source_sha256"]!=source_digest(args.audio):
            raise ValueError("字幕核对记录与音频摘要不一致")
        rows = subtitles.cues(s,review)
        drum_wav = None
        if args.stems_dir or args.words or args.check_vocals:
            if args.start!=0 or not args.full:
                raise ValueError("分轨或逐字字幕请用已裁好的配乐 WAV 并传 --full，不要再次截取")
        if args.check_vocals:
            if not mouths:
                raise ValueError("演唱复核需要在 singers 中提供 mouth_roi")
            voice = stems.verified(args.check_vocals,"人声.wav",args.audio)
        if args.stems_dir:
            if args.mode!="drums" or args.cuts is not None:
                raise ValueError("鼓组分轨只用于自动鼓点切镜")
            drum_wav = stems.verified(args.stems_dir,"鼓组.wav",args.audio)
        words = None
        if args.words:
            words = json.loads(args.words.read_text(encoding="utf-8-sig"))
            if words.get("input_sha256")!=source_digest(args.audio) or review.get("status")=="instrumental":
                raise ValueError("逐字时间线与配乐或校对记录不一致")
            rows = karaoke.check(words,duration,rows)
            print("逐字时刻为候选，请复听检查高亮和停顿")
        if args.burn_lyrics and not rows:
            raise ValueError("叠加歌词需要有时间的字幕")
        status = review.get("status",(words or {}).get("lyrics_status","unverified"))
        if rows and status=="unverified":
            print("字幕时间来自本地材料，未核实官方版本")
        if args.mode=="lyrics" and args.cuts is None and not rows:
            raise ValueError("按歌词切镜需要时间歌词或校订字幕")
        frames,details = mix_timing.timing(args,s,rows,drum_wav or wav,allow_single=bool(singers))
        if drum_wav:
            details["basis"]="isolated_drum_attacks"
        frames,sync = performance.resolve(singers,paths,wav,duration,args.fps,frames,args.cuts is not None)
        details["cut_frames"] = frames[1:-1]
        params = (size,args.fps,args.fit)
        detected,events = visual_cues.locate(rules,paths,sources,params,words,duration,sync)
        warnings = []
        if args.events:
            extra_anchors,extra_events,notes,observations = semantic_events.read(
                args.events,paths,args.fps,words,duration,sync)
            detected.extend(extra_anchors)
            events.extend(extra_events)
            warnings.extend(notes)
        profiles = {src["id"]:mix_video.profile(path,src["stream"])
                    for src,path in zip(sources,paths)}
        tracks = {src["id"]:continuity.track(path,src["stream"])
                  for src,path in zip(sources,paths)} if args.motion_match else None
        shots = mix_plan.plan(frames,args.fps,s,guide,sources,profiles,rows,semantic,args.allow_reuse,
                              sync,detected,args.retime,tracks)
        if args.editor or args.edits:
            clips = mix_plan.checked(guide,sources,duration)[0]
            project = edit_project.prepare(paths,args.audio,shots,sources,args.fps,args.allow_reuse,
                                           clips,args.edits,profiles,args.start)
            if tracks and args.edits:
                for prev,current in zip(shots,shots[1:]):
                    current["transition"] = continuity.seam(tracks,prev,current["id"],current["in_ms"],
                                                            current.get("speed",1))
        warnings.extend(f"{shot['start_ms']} ms 切点运动反向或明暗、动静差异较大"
                        for shot in shots if shot.get("transition",{}).get("review"))
        warnings.extend(f"{e['rule']['name']} 的目标字头待复听" for e in events if e["word_review"])
        if semantic and not any(shot["matched"] for shot in shots):
            raise ValueError("所有镜头均无语义命中，请对照抽帧补充标签或分段主题")
        if semantic:
            missing = [shot["start_ms"] for shot in shots if not shot["matched"]]
            if missing:
                warnings.append(f"以下起点没有语义匹配，按动静与可用范围选镜 / {missing} ms")
        if len(paths)>1 and len({shot["id"] for shot in shots})==1:
            warnings.append("本次只选中一个来源，请核对可用区间和硬性要求")
        record = dict(version=1,audio=args.audio.name,source_start_ms=args.start,duration_ms=duration,
                      fps=args.fps,size=size,fit=args.fit,mode=args.mode,semantic=semantic,
                      timing=details,singers=sync,sources=sources,shots=shots,warnings=warnings,
                      subtitle_status=status,rendered=not args.plan_only)
        ready = tmp/"ready"
        ready.mkdir()
        if args.events:
            record["observations"] = observations
        if not args.plan_only:
            mix_video.render(tmp,ready/"混剪.mp4",paths,sources,shots,wav,size,args.fps,args.fit,duration)
            if args.title or args.artist or args.burn_lyrics:
                extra = karaoke.dialogues(words,*size) if words and args.burn_lyrics else []
                mv_text.overlay(tmp,ready/"混剪.mp4",size,duration,args.title,args.artist,
                                rows if args.burn_lyrics and not extra else [],args.fps,extra)
        if events or mouths:
            checks = []
            vocal = None
            if not args.plan_only:
                checks,notes = visual_cues.verify(ready,paths,sources,params,shots,events,mouths,
                                                 semantic_events.match)
                warnings.extend(notes)
                if args.check_vocals:
                    vocal = vocal_review.check(ready/"混剪.mp4",voice,args.fps,checks)
                    vocal_review.save(ready/"演唱复核.json",vocal)
                    record["vocal_review"] = "演唱复核.json"
                    if vocal["flags"]:
                        warnings.append(f"检查到 {len(vocal['flags'])} 段嘴部与干声疑点，请在复核页听看")
            visual_cues.evidence(ready,events,checks,shots,args.fps,not args.plan_only,vocal)
            record["visual_review"] = "动作核验.json"
        for msg in warnings:
            print(msg)
        record["overlay"] = dict(title=args.title,artist=args.artist,lyrics=args.burn_lyrics,
                                 karaoke=bool(words and args.burn_lyrics))
        if args.editor:
            edit_project.editor(ready,project)
        write_plan(ready,record,[] if args.no_srt else rows)
        embedded = False
        if args.draft:
            embedded = any(t["codec_type"]=="video" for t in mix_video.probe(args.audio)["streams"])
            if embedded:
                extracted = ready/"草稿配乐.wav"
                shutil.copyfile(wav,extracted)
                draft_record = dict(record,source_start_ms=0)
                edit_project.draft(ready,paths,extracted,draft_record)
                record["draft"] = dict(draft_record["draft"],music=extracted.name)
            else:
                edit_project.draft(ready,paths,args.audio,record)
            (ready/"timeline.json").write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf8")
        result = mix_video.publish(ready,args.out)
        if embedded:
            # Resolve against the actual versioned directory after the atomic move.
            content = result/record["draft"]["name"]/"draft_content.json"
            doc = json.loads(content.read_text(encoding="utf-8-sig"))
            doc["materials"]["audios"][0]["path"] = str((result/extracted.name).resolve())
            temp = tmp/"relinked.json"
            temp.write_text(json.dumps(doc,ensure_ascii=False),encoding="utf8")
            temp.replace(content)
        return result


if __name__ == "__main__":
    try:
        print(run(parser().parse_args()).resolve())
    except (ValueError,TypeError,KeyError,OSError,subprocess.CalledProcessError) as exc:
        raise SystemExit(f"混剪未完成 / {exc}")
