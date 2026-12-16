"""Bind returned videos to a storyboard, validate events and assemble local edits."""
from pathlib import Path
import json
import shutil
import subprocess
import tempfile

import concepts
import direct
import direction
import edit_project
import mix_video
import montage
import score
import studio
import visual_cues


def checked(package,work):
    meta = direct.read(package/"takes.json")
    plan = direct.read(package/"plan.json")
    job,track = studio.load(work)
    if (meta["project"]!=score.source_digest(work/"project.json") or
            meta.get("reference_hash")!=job.get("reference_hash") or
            meta["audio_hash"]!=score.source_digest(package/"配乐.wav") or
            meta["plan_hash"]!=score.source_digest(package/"plan.json")):
        raise ValueError("请使用同一项目导出的原始计划和配乐")
    shots = direct.compile_plan(track,plan)
    if len(meta["takes"])!=len(shots) or meta["fps"]!=job["fps"]:
        raise ValueError("回片清单与项目不一致")
    for i,(t,s) in enumerate(zip(meta["takes"],shots),1):
        if (t["id"]!=i or t["file"]!=f"{i:03}.mp4" or t["role"]!=s["role"] or
                any(t[k]!=s[k] for k in ("start_frame","end_frame")) or
                t["events"]!=[e["frame"]-s["start_frame"] for e in s["events"]]):
            raise ValueError(f"第 {i} 镜清单与原计划不一致")
    return meta,plan,shots


def align(take,opts,paths,sources,params,duration):
    if not isinstance(opts,dict) or set(opts)-{"in_ms","event","observed_ms","detect","sha256"}:
        raise ValueError("检查入点记录字段")
    fps = params[1]
    i = take["id"]
    if "sha256" in opts and opts["sha256"]!=score.source_digest(paths[i-1]):
        raise ValueError("素材摘要不符，请检查回片编号")
    if "detect" in opts or "observed_ms" in opts:
        if "in_ms" in opts or ("detect" in opts and "observed_ms" in opts):
            raise ValueError("入点只选一种校时方法")
        if take["role"]=="singer":
            raise ValueError("主唱请使用专用演唱校时流程")
        n = opts.get("event",1)
        if type(n)!=int or not 1<=n<=len(take["events"]):
            raise ValueError("动作序号越界")
        target = take["events"][n-1]
        if "detect" in opts:
            rule = dict(opts["detect"])
            rule.update(id=i,name=f"镜头{i}动作{n}",ms=round((take["start_frame"]+target)*1000/fps))
            _,ev = visual_cues.locate([rule],paths,sources,params,None,duration,{})
            actual = ev[0]["source_frame"]*1000/fps
        else:
            actual = opts["observed_ms"]
            if type(actual)!=int or not 0<=actual<sources[i-1]["duration_ms"]:
                raise ValueError("回片动作位置越界")
            ev = []
        return actual-target*1000/fps,[dict(event=n,observed_ms=actual)],ev
    if "event" in opts:
        raise ValueError("动作序号缺少检测条件或已观测时刻")
    start = opts.get("in_ms",0)
    if type(start)!=int:
        raise ValueError("入点需为整数毫秒")
    return start,[],[]


def collect(meta,takes,params,duration):
    config = takes/"offsets.json"
    rules = direct.read(config) if config.exists() else {}
    if not isinstance(rules,dict) or set(rules)-{t["file"] for t in meta["takes"]}:
        raise ValueError("offsets.json 包含未知镜头")
    errors,shots,events,paths,sources = [],[],[],[],[]
    for t in meta["takes"]:
        i = t["id"]
        file = t["file"]
        paths.append((takes/file).resolve())
        sources.append(None)
        try:
            if not paths[-1].is_file():
                raise ValueError("缺少回片，请按清单补入对应文件")
            if meta.get("reference_hash") and score.source_digest(paths[-1]) in (
                    meta["reference_hash"],meta.get("proxy_hash")):
                raise ValueError("这是参考 MV 的原样副本，请更换为对应的生成回片")
            sources[-1] = mix_video.video_info(paths[-1],i)
            start,anchors,ev = align(t,rules.get(file,{}),paths,sources,params,duration)
            a,z = t["start_frame"],t["end_frame"]
            end = start+(z-a)*1000/params[1]
            available = sources[-1]["duration_ms"]
            if start<-.001 or end>available+.999:
                raise ValueError(f"需要 {start:.2f}–{end:.2f} ms，可用 0–{available} ms，调整入点或更换回片")
            events.extend(ev)
            shots.append(dict(id=i,file=file,role=t["role"],start_frame=a,end_frame=z,
                start_ms=round(a*1000/params[1]),end_ms=round(z*1000/params[1]),
                in_ms=max(0,start),out_ms=min(end,available),speed=1,anchors=anchors,
                matched=[],reused=False))
        except (ValueError,OSError,TypeError,KeyError,subprocess.CalledProcessError) as exc:
            errors.append(dict(id=i,file=file,reason=str(exc)))
    return errors,shots,events,paths,sources


def assemble(work,package,takes,out,size="1280x720",draft=False,editor=False,edits=None):
    job,track = studio.load(work)
    meta,_,_ = checked(package,work)
    if job.get("reference"):
        meta["proxy_hash"] = score.source_digest(work/"frames"/"reference.mp4")
    fps,duration = job["fps"],job["duration_ms"]
    dims = tuple(map(int,size.split("x")))
    if len(dims)!=2 or any(n%2 or not 16<=n<=8192 for n in dims):
        raise ValueError("尺寸需要两个 16 到 8192 之间的偶数")
    params = dims,fps,"contain"
    wav = (package/"配乐.wav").resolve()
    errors,shots,events,paths,sources = collect(meta,takes,params,duration)
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        tmp = Path(td)
        ready = tmp/"ready"
        ready.mkdir()
        if errors:
            studio.save(ready/"failures.json",errors)
            report = mix_video.publish(ready,out.with_name(out.name+"-review"))
            raise ValueError(f"{len(errors)} 镜需要处理，见 {report/'failures.json'}")
        # Repeated copies have the same content but distinct shot ownership.
        if editor or edits:
            clips = [(i+1,0,s["duration_ms"],[]) for i,s in enumerate(sources)]
            profiles = {i+1:mix_video.profile(p,sources[i]["stream"])
                        for i,p in enumerate(paths)} if edits else {}
            project = edit_project.prepare(paths,wav,shots,sources,fps,False,clips,edits,profiles)
            if editor:
                edit_project.editor(ready,project)
        mix_video.render(tmp,ready/"混剪.mp4",paths,sources,shots,wav,*params,duration)
        warnings = []
        if events:
            _,warnings = visual_cues.verify(ready,paths,sources,params,shots,events,{})
        record = dict(version=1,mode=job["mode"],sources=sources,shots=shots,rendered=True,
                      audio=wav.name,source_start_ms=0,duration_ms=duration,
                      size=dims,fit="contain",fps=fps,warnings=warnings,events=events)
        if (package/"歌词字幕.srt").exists():
            shutil.copyfile(package/"歌词字幕.srt",ready/"歌词字幕.srt")
        if draft:
            edit_project.draft(ready,paths,wav,record)
        montage.write_plan(ready,record,[])
        return mix_video.publish(ready,out)


def review(work,packages,out):
    if len(packages)<2 or len(set(p.resolve() for p in packages))<2:
        raise ValueError("请选择至少两份不同方案")
    _,track = studio.load(work)
    plans,summary = [],[]
    for folder in packages:
        meta = direct.read(folder/"takes.json")
        plan = direct.read(folder/"plan.json")
        if meta.get("track")!=[track[k] for k in ("source_sha256","source_start_ms","duration_ms")]:
            raise ValueError("方案音源或选段与工作目录不符")
        if meta["plan_hash"]!=score.source_digest(folder/"plan.json"):
            raise ValueError("计划已变更，请先重新编译")
        if meta["audio_hash"]!=score.source_digest(folder/"配乐.wav"):
            raise ValueError("配乐已变更")
        if summary and summary[0]["audio_hash"]!=meta["audio_hash"]:
            raise ValueError("需比较同一录音和选段")
        shots = direct.compile_plan(track,plan)
        notes = direction.audit(plan,shots)["warnings"]
        for i,s in enumerate(shots,1):
            if s["end"]-s["start"]<400:
                notes.append(dict(shot=i,
                                  ms=s["start"],message="短镜请从长回片选动作入点，检查是否只需接镜"))
        summary.append(dict(folder=folder.name,audio_hash=meta["audio_hash"],mode=meta["mode"],
                            shots=len(shots),issues=notes))
        plans.append(folder/"plan.json")
    result = concepts.compare(work,plans,rhythm_only=True)
    result["directors"] = summary
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("x",encoding="utf8") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
    return out
