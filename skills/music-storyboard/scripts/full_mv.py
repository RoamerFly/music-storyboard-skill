"""Compose a full-song batch of visual prompts. No model calls or video rendering."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import tempfile
import wave

import deliver
import direct
import direction
import score
import subtitles


def decode(audio, wav):
    subprocess.run(["ffmpeg","-nostdin","-v","error","-n","-i",str(audio.resolve()),
                    "-map","0:a:0","-vn","-map_metadata","-1","-c:a","pcm_s16le",str(wav)],check=True)
    with wave.open(str(wav),"rb") as src:
        rate,frames = src.getframerate(),src.getnframes()
    return dict(duration_ms=round(1000*frames/rate),sample_rate=rate,samples=frames)


def initialize(audio, work, fps=24):
    direct.require(1<=fps<=120,"检查帧率")
    work.mkdir(exist_ok=True,parents=True)
    target=work/"full-score.json"
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        info=decode(audio,Path(tmp)/"source.wav")
    direct.require(info["duration_ms"]>=500,"音频太短")
    data=dict(source=audio.name,source_sha256=score.source_digest(audio),source_start_ms=0,fps=fps,**info)
    with target.open("x",encoding="utf8") as f:
        json.dump(data,f,ensure_ascii=False,indent=2)
    return data


def state_check(state, shot, where):
    for key in ("in_state","out_state"):
        values=shot.get(key,{})
        direct.require(isinstance(values,dict) and all(
            k.strip() and isinstance(v,str) and v.strip() for k,v in values.items()),
            f"{where} 的 {key} 需要非空属性名与文本值")
        for prop,value in values.items():
            if key=="in_state" and prop in state and state[prop]!=value:
                raise ValueError(f"{where} 的「{prop}」应为 {state[prop]}，实际声明为 {value}")
            state[prop]=value


def section_plan(plan,section,wardrobe):
    registry=plan.get("characters",{})
    cast=section.get("cast",[])
    direct.require(isinstance(cast,list) and all(isinstance(c,str) and c.strip() for c in cast)
                   and len(cast)==len(set(cast)),"角色名单重复或格式错误")
    changes=section.get("wardrobe",{})
    direct.require(isinstance(changes,dict) and set(changes)<=set(cast),"换装角色必须在本段出镜")
    lock=[plan["lock"]]
    for person in cast:
        direct.require(person in registry, f"未登记角色 {person}")
        role=registry[person]
        lock.append(direct.visual_text(role,"appearance"))
        outfits=role.get("outfits",{})
        if outfits:
            previous=wardrobe.get(person,role.get("default"))
            choice=changes.get(person,previous)
            direct.require(choice in outfits,f"{person} 未定义造型 {choice}")
            if choice!=previous:
                direct.check_text(section,"transition")
            wardrobe[person]=choice
            lock.append(direct.visual_text(outfits,choice))
        elif person in changes:
            raise ValueError(f"{person} 未登记服装")
    if "setting" in section:
        lock.append(direct.visual_text(section,"setting"))
    count=section.get("reference_images",plan.get("reference_images"))
    direct.require(count is None or (type(count) is int and count>=0),"参考图数量需要非负整数")
    return dict(title=section["name"],arc=plan["arc"],lock="".join(lock),
                avoid_actions=section.get("avoid_actions",plan.get("avoid_actions",[])),
                shots=section["shots"],reference_images=count)


def compile_batch(track, plan, profile=None):
    direct.check_text(plan,"title","arc","lock")
    sections=plan["sections"]
    direct.require(sections and sections[0]["start"]==0,"全曲首段须从 0 开始")
    ends=[s["start"] for s in sections[1:]]+[track["duration_ms"]]
    direct.require(all(type(t) is int for t in [sections[0]["start"],*ends]),"分段起止须为整数毫秒")
    files,parts,warnings,previous,props,wardrobe={},[],[],{},{},{}
    movement=[]
    for number,(section,end) in enumerate(zip(sections,ends),1):
        start=section["start"]
        name=section["name"]
        try:
            direct.require(start<end,"乐段起点须递增且不能达到曲尾")
            direct.require(name not in previous,"乐段名称重复")
            if "reset" in section:
                direct.check_text(section,"transition")
                direct.require(isinstance(section["reset"],list),"reset 需要列出要重设的状态名")
                for key in section["reset"]:
                    direct.require(key in props,f"未记录状态 {key}")
                    del props[key]
            local=section_plan(plan,section,wardrobe)
            context=dict(track,source_start_ms=start,duration_ms=end-start)
            shots=direct.compile_plan(context,local)
            if track.get("instrumental") and any(s["role"]=="singer" for s in shots):
                raise ValueError("无人声录音含主唱镜头")
            for index,shot in enumerate(local["shots"],1):
                state_check(props,shot,f"第 {index} 镜")
            signature=[subtitles.normalized(e["action"]) for shot in shots for e in shot["events"]]
            parent=section.get("repeat_of")
            if parent is not None:
                direct.require(parent in previous,"repeat_of 只能引用较早的乐段名")
                direct.check_text(section,"variation")
                if signature==previous[parent]:
                    warnings.append(dict(section=name,code="repeat",source_ms=start,
                                         message="重复段动作完全相同，检查是否有意复现"))
            previous[name]=signature
            checks=direction.audit(local,shots)
            movement.extend(dict(row,section=name,source_start_ms=start+row["start_ms"],
                                 source_end_ms=start+row["end_ms"]) for row in checks["motion"])
            for note in checks["warnings"]:
                warnings.append(dict(note,section=name,source_ms=start+note["ms"]))
            batch,report=deliver.prepare_parts(context,local,shots,None,profile)
            for part in report:
                text=batch[part["file"]]
                filename=f"视频提示词-{len(parts)+1:03}.txt"
                files[filename]=text
                at=start+part["start_ms"]
                parts.append(dict(part,file=filename,section=name,start_ms=at,
                                  end_ms=at+part["duration_ms"],cast=section.get("cast",[]),
                                  reference_images=local["reference_images"]))
        except (ValueError,KeyError,TypeError,AttributeError) as exc:
            raise ValueError(f"第 {number} 段 {name}（{start}–{end} 毫秒）/ {exc}") from exc
    return files,dict(duration_ms=track["duration_ms"],parts=parts,warnings=warnings,motion=movement)


def write_index(path,parts):
    with path.open("x",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["文件","原曲起点","原曲终点","时长毫秒","镜头数","动作数","字符数","参考图数"])
        for p in parts:
            writer.writerow([p["file"],subtitles.timestamp(p["start_ms"]),subtitles.timestamp(p["end_ms"]),
                             p["duration_ms"],p["last_shot"]-p["first_shot"]+1,p["events"],p["chars"],
                             p["reference_images"]])


def write_player(path,title,report,files,rows):
    payload=dict(title=title,duration_ms=report["duration_ms"],rows=rows,lyrics_status=report["lyrics_status"],
                 parts=[dict(p,text=files[p["file"]]) for p in report["parts"]])
    content=json.dumps(payload,ensure_ascii=False).replace("<",r"\u003c")
    template=Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    path.write_text(template.replace("__PROJECT__",content),encoding="utf8")


def run(audio,work,plan,profile=None,out=None,player=False):
    track=direct.read(work/"full-score.json")
    direct.require(track["source_start_ms"]==0 and audio.name==track["source"] and
                   score.source_digest(audio)==track["source_sha256"],"请核对原录音与全曲分析摘要")
    review=subtitles.read_review(work,track)
    rows=subtitles.cues(track,review)
    if review.get("status")!="instrumental":
        for i,row in enumerate(review.get("cues",[]),1):
            end=row.get("end_ms")
            direct.require(0<=row["ms"]<track["duration_ms"] and
                           (end is None or end<=track["duration_ms"]),f"第 {i} 条全曲字幕越界")
    context=subtitles.reviewed_score(track,rows,review)
    context["instrumental"]=review.get("status")=="instrumental"
    cfg=direct.read(profile) if profile is not None else {}
    direct.require(isinstance(cfg,dict),"生成限制须为 JSON 对象")
    arrangement=direct.read(plan)
    files,report=compile_batch(context,arrangement,cfg)
    report.update(subtitle_lines=len(rows),lyrics_status=review.get("status","unverified"))
    if out is None:
        return report
    direct.require(not out.exists() and not out.is_symlink(),"请另选新的成品目录")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        ready=Path(tmp)/"ready"
        ready.mkdir()
        info=decode(audio,ready/"配乐.wav")
        direct.require(all(track[k]==v for k,v in info.items()),"原曲样本数或时长变化，请重新分析")
        for filename,text in files.items():
            (ready/filename).write_text(text,encoding="utf8",newline="\n")
        subtitles.write_srt(ready/"歌词字幕.srt",rows)
        write_index(ready/"分段时间表.csv",report["parts"])
        if player:
            write_player(ready/"分镜试听.html",arrangement["title"],report,files,rows)
        ready.rename(out)
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio",type=Path)
    p.add_argument("work",type=Path)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument("--init",action="store_true")
    group.add_argument("--check-only",action="store_true")
    group.add_argument("--out",type=Path)
    p.add_argument("--fps",type=int,default=24)
    p.add_argument("--plan",type=Path)
    p.add_argument("--profile",type=Path)
    p.add_argument("--player",action="store_true",help="include offline prompt browser alongside the WAV")
    args=p.parse_args()
    try:
        if args.init:
            data=initialize(args.audio,args.work,args.fps)
        else:
            data=run(args.audio,args.work,args.plan or args.work/"mv.json",args.profile,args.out,args.player)
        print(json.dumps(data,ensure_ascii=False,indent=2))
    except (OSError,ValueError,KeyError,TypeError,AttributeError,wave.Error,subprocess.CalledProcessError) as exc:
        raise SystemExit(f"整曲分镜失败 / {exc}")
