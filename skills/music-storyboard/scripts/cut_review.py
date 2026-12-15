"""Compare generation lengths and prepare separate, visual-only continuity drafts."""
import argparse
import csv
from bisect import bisect_right
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import tempfile
import wave

import clip_limits
import deliver
import direct
import direction
import full_mv
import highlights
import score
import subtitles


def timeline(plan, duration):
    sections = plan["sections"] if "sections" in plan else [dict(start=0, shots=plan["shots"])]
    result = []
    for group, section in enumerate(sections, 1):
        base = section["start"]
        for number, shot in enumerate(section["shots"], 1):
            result.append(dict(section=group, shot=number, start=base+shot["start"], raw=shot,
                               events=[(base+e["ms"], e["action"]) for e in shot["events"]]))
    for row, end in zip(result, [r["start"] for r in result[1:]]+[duration]):
        row["end"] = end
    return result


def windows(rows):
    """Bounds are inclusive. Shots may move within a section, never across a scene lock."""
    result = {}
    for left,right in zip(rows, rows[1:]):
        at = right["start"]
        hold = left["raw"].get("min_hold_ms",1)
        prep = right["raw"].get("min_prep_ms",0)
        direct.require(type(hold) is int and hold>=1 and type(prep) is int and prep>=0,
                       "min_hold_ms 须为正整数，min_prep_ms 须为非负整数")
        lo = left["events"][-1][0]+hold
        hi = right["events"][0][0]-prep
        locked = left["section"]!=right["section"]
        if locked:
            lo,hi = max(lo,at),min(hi,at)
        result[at] = dict(at_ms=at, earliest_ms=lo, latest_ms=hi, section_lock=locked,
                          within_bounds=lo<=at<=hi)
    return result


def classify(rows, step, duration):
    direct.require(type(step) is int and step>=500, "固定时长须为至少 500 的整数毫秒")
    points = [r["start"] for r in rows]
    bounds = windows(rows)
    cuts = []
    for t in range(step,duration,step):
        i = bisect_right(points,t)-1
        r = rows[i]
        item = dict(at_ms=t, section=r["section"], shot=r["shot"])
        if t == r["start"]:
            item["kind"] = "boundary" if bounds[t]["within_bounds"] else "margin"
        else:
            a = r["start"]
            for k,(b,action) in enumerate(r["events"],1):
                if t<=b:
                    item.update(kind="landing" if t==b else "action", event=k, text=action,
                                interval_ms=[a,b])
                    break
                a = b
            else:
                item.update(kind="ending", text=r["raw"].get("ending","保持最后的构图和姿态。"),
                            interval_ms=[a,r["end"]])
            neighbors = [bounds[p] for p in (r["start"],r["end"]) if p in bounds]
            item["nearby_boundaries"] = neighbors
            item["movable_from_ms"] = [w["at_ms"] for w in neighbors
                                      if w["earliest_ms"]<=t<=w["latest_ms"]]
        cuts.append(item)
    return dict(step_ms=step, cuts=cuts, conflicts=sum(c["kind"]!="boundary" for c in cuts),
                tail_ms=duration%step, missing_ms=(-duration)%step)


def revise(plan, duration, joins):
    """Apply assistant-authored visual states, leaving every event and ID intact."""
    draft = deepcopy(plan)
    rows = timeline(draft,duration)
    limits = windows(rows)
    positions = {r["start"]:i for i,r in enumerate(rows)}
    seen = set()
    direct.require(isinstance(joins,list),"衔接说明须为数组")
    for join in joins:
        at = join["at_ms"]
        to = join.get("move_to_ms",at)
        direct.require(type(at) is int and type(to) is int and at in limits and at not in seen,
                       f"衔接点 {at} 重复或不是原镜头边界")
        seen.add(at)
        w = limits[at]
        direct.require(w["earliest_ms"]<=to<=w["latest_ms"],
                       f"切点 {at} 超出可用范围 {w['earliest_ms']}–{w['latest_ms']}")
        i = positions[at]
        prev,cur = rows[i-1]["raw"],rows[i]["raw"]
        cur["start"] += to-at
        if "ending" in join:
            prev["ending"] = direct.visual_text(join,"ending")
        fields = ("view","pose","gaze","prop","motion")
        if any(k in join for k in fields):
            cur["scene"] = "".join(direct.visual_text(join,k) for k in fields)
        direct.require(to!=at or "ending" in join or "view" in join, "衔接说明没有改动")
    return draft


def audit(track, plan, cfg):
    if "sections" in plan:
        return full_mv.compile_batch(track,plan,cfg)
    shots = direct.compile_plan(track,plan)
    props = {}
    for i,s in enumerate(plan["shots"],1):
        full_mv.state_check(props,s,f"第 {i} 镜")
    if track.get("instrumental") and any(s["role"]=="singer" for s in shots):
        raise ValueError("无人声录音含主唱镜头")
    files,parts = deliver.prepare_parts(track,plan,shots,None,cfg)
    for p in parts:
        p["end_ms"] = p["start_ms"]+p["duration_ms"]
        p.update(section=plan["shots"][p["first_shot"]-1]["name"],reference_images=plan.get("reference_images"))
    checks = direction.audit(plan,shots)
    return files,dict(parts=parts,warnings=checks["warnings"],motion=checks["motion"])


def append_hold(track, text, keep, step, hold, cfg):
    direct.require(0<keep<=step, "保留时长超出生成时长")
    if keep<step:
        direct.require(not direction.DEPENDENCY.search(hold) and not direction.TIME.search(hold),
                       "停留画面须独立描述，不另写时间")
        text = f"{step/1000:g} 秒。"+text.split(" 秒。",1)[1]
        text += f"{keep/1000:g}–{step/1000:g} 秒　{direct.visual_text(dict(hold=hold),'hold')}\n"
    direct.check_lyrics(track,text)
    direct.require(len(text)<=cfg.get("max_chars",len(text)),
                   f"停留后共 {len(text)} 字符，超过上限")
    clip_limits.check_images(cfg,text,"停留画面")
    return text


def hold_each(track, plan, cfg, step, hold):
    """Keep the editorial timeline independent of per-generation padded durations."""
    direct.require(type(step) is int and step>=500, "固定时长须为至少 500 的整数毫秒")
    direct.require(step<=cfg.get("max_clip_ms",step),"固定生成时长超过通用上限")
    base = dict(cfg,max_clip_ms=step)
    files,info = audit(track,plan,base)
    total = 0
    for p in info["parts"]:
        name,keep = p["file"],p["duration_ms"]
        try:
            text = append_hold(track,files[name],keep,step,hold,cfg)
        except ValueError as e:
            raise ValueError(f"{name} / {e}") from e
        files[name] = text
        p.update(chars=len(text),keep_ms=keep,generated_ms=step,trim_ms=step-keep)
        total += step-keep
    info.update(trim_total_ms=total,status="trim_required" if total else "review")
    return files,info


def write_trim(path, parts):
    with path.open("x", encoding="utf-8-sig",newline="") as f:
        w = csv.writer(f)
        w.writerow(["文件","时间线起点","时间线终点","生成毫秒","从头保留毫秒","去掉尾部毫秒","字符数"])
        for p in parts:
            w.writerow([p["file"],subtitles.timestamp(p["start_ms"]),subtitles.timestamp(p["end_ms"]),
                        p["generated_ms"],p["keep_ms"],p["trim_ms"],p["chars"]])


def tail_preview(track, plan, cfg, step, hold):
    """Explicit trim-only option. Extra time belongs to the generated picture, never the WAV."""
    direct.require("sections" not in plan,"整曲请先核对乐段与全曲切点")
    duration = track["duration_ms"]
    tail = duration%step
    extra = step-tail
    direct.require(tail>0,"当前规格无需尾部停留")
    limits = clip_limits.limits(cfg,None,plan)
    shots = direct.compile_plan(track,plan)
    # Only the final shot may extend. Earlier segments remain subject to the exact profile.
    shots[-1]["end"] += extra
    files,info = deliver.prepare_parts(track,plan,shots,None,limits)
    last = info[-1]
    name = last["file"]
    original = direct.compile_plan(track,plan)
    text = deliver.render_prompt(track,plan,original,last["first_shot"]-1,len(original))
    text = append_hold(track,text,tail,step,hold,limits)
    files[name] = text
    last.update(chars=len(text), duration_ms=tail)
    for p in info:
        p.update(generated_ms=step,keep_ms=p["duration_ms"],trim_ms=step-p["duration_ms"],
                 end_ms=p["start_ms"]+p["duration_ms"],section=plan["shots"][p["first_shot"]-1]["name"],
                 reference_images=plan.get("reference_images"))
    return files,info


def inspect(track, plan, profile, steps, joins=None, tail_hold=None, pad_to=None):
    direct.require(isinstance(profile,dict) and "allowed_ms" not in profile,
                   "用 --fixed 指定待比较的时长，通用限制文件请省略 allowed_ms")
    duration = track["duration_ms"]
    audit(track,plan,{})
    base = timeline(plan,duration)
    draft = revise(plan,duration,[] if joins is None else joins)
    audit(track,draft,{})
    rows = timeline(draft,duration)
    bounds = windows(rows)
    actions = []
    for a,b in zip(base,rows):
        direct.require(a["events"]==b["events"], "改稿改变动作或落点")
        for k,(ms,_) in enumerate(b["events"],1):
            actions.append(dict(section=b["section"],shot=b["shot"],event=k,ms=ms,
                                source_ms=track["source_start_ms"]+ms,delta_ms=ms-a["events"][k-1][0]))
    report = dict(duration_ms=duration, source_start_ms=track["source_start_ms"], actions=actions,
                  boundaries=list(bounds.values()), variants={})
    outputs = {}
    for step in [None,*dict.fromkeys(steps)]:
        name = f"fixed-{step}" if step is not None else "elastic"
        spec = {}
        cfg = dict(profile)
        if step is not None:
            spec = classify(rows,step,duration)
            if joins:
                spec["original_conflicts"] = classify(base,step,duration)["conflicts"]
            cfg["allowed_ms"] = [step]
        report["variants"][name] = spec
        try:
            direct.require(all(w["within_bounds"] for w in bounds.values()),"现有镜头边界不满足预留时长")
            files,info = audit(track,draft,cfg)
            spec.update(status="review", **info)
            outputs[name] = files
        except ValueError as exc:
            spec.update(status="revise",reason=str(exc))
            if (tail_hold is not None and step is not None and spec["tail_ms"] and
                    not spec["conflicts"] and "sections" not in plan and
                    all(w["within_bounds"] for w in bounds.values())):
                try:
                    files,parts = tail_preview(track,draft,cfg,step,tail_hold)
                    spec.update(status="trim_required",parts=parts,trim_total_ms=spec["missing_ms"],
                                exact_issue=spec.pop("reason"))
                    outputs[name] = files
                except ValueError as why:
                    spec["tail_issue"] = str(why)
    if pad_to is not None:
        direct.require(tail_hold is not None,"请用 --tail-hold 描述多余画面的停留状态")
        name = f"trim-{pad_to}"
        try:
            direct.require(all(w["within_bounds"] for w in bounds.values()),"现有镜头边界不满足预留时长")
            outputs[name],report["variants"][name] = hold_each(track,draft,profile,pad_to,tail_hold)
        except ValueError as exc:
            report["variants"][name] = dict(status="revise",reason=str(exc))
    return draft,report,outputs


def run(audio,work,plan_file,out,profile=None,steps=(5000,10000),joins=None,tail_hold=None,pad_to=None,
        player=False):
    plan = direct.read(plan_file)
    full = "sections" in plan
    track = direct.read(work/("full-score.json" if full else "score.json"))
    direct.require(track["source"]==audio.name and track.get("source_sha256")==score.source_digest(audio),
                   "录音与分析摘要不符")
    direct.require(track.get("requested_ms",track["duration_ms"])==track["duration_ms"],"选段超出原曲")
    review = subtitles.read_review(work,track)
    rows = subtitles.cues(track,review)
    track = subtitles.reviewed_score(track,rows,review)
    track["instrumental"] = review.get("status")=="instrumental"
    draft,report,outputs = inspect(track,plan,direct.read(profile) if profile else {},steps,
                                  direct.read(joins) if joins else [],tail_hold,pad_to)
    direct.require(not out.exists() and not out.is_symlink(),"请使用新的复核目录")
    out.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        ready = Path(tmp)/"ready"
        ready.mkdir()
        direct.save(ready/"draft.json",draft)
        direct.save(ready/"cut-review.json",report)
        for name,files in outputs.items():
            folder = ready/name
            folder.mkdir()
            for file,text in files.items():
                (folder/file).write_text(text,encoding="utf8",newline="\n")
            spec = report["variants"][name]
            if "trim_total_ms" in spec:
                write_trim(folder/"裁尾时间表.csv",spec["parts"])
            if player:
                if full:
                    info = full_mv.decode(audio,folder/"配乐.wav")
                    direct.require(all(track[k]==v for k,v in info.items()),"整曲样本数或时长变化")
                else:
                    wav = highlights.cut(audio,folder,track["source_start_ms"],track["duration_ms"],make_mp3=False)
                    wav.rename(folder/"配乐.wav")
                subtitles.write_srt(folder/"歌词字幕.srt",rows)
                if "trim_total_ms" not in spec:
                    full_mv.write_index(folder/"分段时间表.csv",spec["parts"])
                payload = dict(duration_ms=track["duration_ms"],parts=spec["parts"],
                               lyrics_status=review.get("status","unverified"))
                full_mv.write_player(folder/"分镜试听.html",draft["title"],payload,files,rows)
        ready.rename(out)
    return report


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("audio","work","plan","out"):
        p.add_argument(key,type=Path)
    p.add_argument("--profile",type=Path)
    p.add_argument("--fixed",type=int,action="append")
    p.add_argument("--joins",type=Path)
    p.add_argument("--tail-hold",help="optional visual hold for trimming a short plan's last clip")
    p.add_argument("--pad-to-ms",type=int,help="also offer a separate per-part trim schedule")
    p.add_argument("--player",action="store_true",help="include original audio, captions and local review page")
    args = p.parse_args()
    try:
        report = run(args.audio,args.work,args.plan,args.out,args.profile,args.fixed or (5000,10000),
                     args.joins,args.tail_hold,args.pad_to_ms,args.player)
        for name,info in report["variants"].items():
            print(name,info["status"],len(info.get("parts",[])),info.get("reason",""))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,subprocess.CalledProcessError,wave.Error) as exc:
        raise SystemExit(f"切点复核失败 / {exc}")
