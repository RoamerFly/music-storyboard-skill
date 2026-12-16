"""Resolve a local cast and compile reviewed, frame-locked or adapted storyboards."""
from pathlib import Path
import copy
import tempfile

import deliver
import direct
import mix_video
import score
import studio


def names(values, label):
    if not isinstance(values,list) or any(not isinstance(x,str) or not x.strip() for x in values):
        raise ValueError(f"{label} 应为文本数组")
    return values


def library(path):
    data = direct.read(path)
    people = data["people"]
    if not isinstance(people,list) or not people:
        raise ValueError("缺少角色")
    ids = set()
    for p in people:
        direct.check_text(p,"id","look")
        if p["id"]=="auto" or p["id"] in ids:
            raise ValueError("角色编号重复")
        ids.add(p["id"])
        names(p.get("can",[]),"动作能力")
        if "image" in p:
            p["image"] = studio.media(path.parent,p["image"])
            p["hash"] = score.source_digest(Path(p["image"]))
    if data.get("lead") not in ids:
        raise ValueError("请指定已登记的主角")
    for link in data.get("relationships",[]):
        if link["from"] not in ids or link["to"] not in ids:
            raise ValueError("关系含有未知角色")
        direct.check_text(link,"relation")
    return data


def cast_event(event, cast, adapt=False):
    """Preserve named assignments. Prefer the lead and an applicable variant."""
    who = event.get("actor","auto")
    pool = sorted(cast["people"],key=lambda p:p["id"]!=cast["lead"])
    variants = [event]
    if adapt:
        variants.extend(event.get("alternatives",[]))
    elif event.get("alternatives"):
        raise ValueError("动作复刻请保留原动作，改动道具请用 adapt")
    for person in pool:
        if who not in ("auto",person["id"]):
            continue
        if "relation" in event and not any(
                edge["from"]==person["id"] and edge["to"]==cast["lead"]
                and edge["relation"]==event["relation"] for edge in cast.get("relationships",[])):
            continue
        for k,variant in enumerate(variants):
            if variant.get("actor","auto") not in ("auto",person["id"]):
                continue
            if not set(names(variant.get("requires",[]),"动作要求")) <= set(person.get("can",[])):
                continue
            txt = direct.visual_text(variant,"action")
            if "{actor}" not in txt:
                raise ValueError("自动选角的动作需要 {actor} 占位")
            return dict(actor=person["id"],variant=k,action=txt.replace("{actor}",person["id"]))
    raise ValueError(f"没有满足条件的角色 / {who}，请核对角色能力或提供可做的改编")


def resolve(job,script,index):
    mode = job["mode"]
    direct.check_text(script,"lock","title","arc")
    plan = copy.deepcopy(script)
    cast = job.get("cast")
    assignments = []
    if cast:
        look = []
        n = 0
        for p in cast["people"]:
            prefix = ""
            if "image" in p:
                if score.source_digest(Path(p["image"]))!=p["hash"]:
                    raise ValueError(f"参考图已变更 / {p['id']}")
                n+=1
                prefix = f"图{n} "
            look.append(f"{prefix}{p['id']}，{p['look']}。")
        plan["lock"] += " " + "".join(look)
    def assign(row):
        if cast and ("actor" in row or "{actor}" in row["action"] or "requires" in row or "relation" in row):
            return cast_event(row,cast,mode!="match")
        if any(k in row for k in ("requires","actor","alternatives","relation")) or "{actor}" in row["action"]:
            raise ValueError("动作需要登记角色库及指定角色")
        return dict(action=row["action"])
    def performer(row, choice, scene):
        if not cast:
            return
        # A group lock also describes bystanders. Scope anatomy to the actor
        # only when the action or its camera description identifies one person.
        for text in (choice["action"],scene):
            people = [p for p in cast["people"] if p["id"] in text]
            if len(people)==1:
                row["actor_look"] = people[0]["look"]
            if people:
                break
    if mode=="match":
        rows = plan.pop("observations")
        if [r["id"] for r in rows]!=[s["id"] for s in index["shots"]]:
            raise ValueError("复刻镜头缺漏或顺序变更，请按索引填写")
        plan["shots"] = []
        for ref,row in zip(index["shots"],rows):
            direct.check_text(row,"camera","direction","action")
            f = row["beat_frame"]
            if type(f)!=int or not ref["first"]<=f<ref["end"]:
                raise ValueError(f"第 {row['id']} 镜动作越界")
            resolved = assign(row)
            assignments.append(dict(id=row["id"],frame=f,**resolved))
            event = dict(ms=round(f*1000/job["fps"]),action=resolved["action"])
            performer(event,resolved,row["camera"])
            plan["shots"].append(dict(start=ref["start_ms"],name=f"镜头 {row['id']}",
                scene=row["camera"]+"。"+row["direction"]+"。",source_ids=[row["id"]],
                why="按已复核的原片动作和机位",ending=row.get("ending","保持收势。"),
                events=[event]))
    elif mode in ("adapt","music"):
        for i,shot in enumerate(plan["shots"],1):
            if mode=="adapt":
                ids = shot.get("source_ids")
                if not isinstance(ids,list) or not ids or any(
                        type(n)!=int or not 1<=n<=len(index["shots"]) for n in ids):
                    raise ValueError(f"第 {i} 镜需要有效的原片镜号 source_ids")
            for event in shot["events"]:
                choice = assign(event)
                assignments.append(dict(id=i,ms=event["ms"],**choice))
                event["action"] = choice["action"]
                performer(event,choice,shot["scene"])
    else:
        raise ValueError("已有素材请执行 mix")
    return plan, assignments


def bind(index):
    return [(x["first"],x["end"]) for x in index["shots"]]


def compile_story(work,script,out,lengths=None):
    job,track = studio.load(work)
    index = direct.read(work/"index.json") if job["mode"] in ("adapt","match") else None
    if index:
        if score.source_digest(Path(job["reference"]))!=job["reference_hash"]:
            raise ValueError("MV 参考已变化")
        if score.source_digest(work/"index.json")!=job["index_hash"]:
            raise ValueError("镜头索引已变化，请用 cut_frames 新建修订项目")
    plan,cast = resolve(job,direct.read(script),index)
    shots = direct.compile_plan(track,plan)
    if job["mode"]=="match" and bind(index)!=[(s["start_frame"],s["end_frame"]) for s in shots]:
        raise ValueError("复刻帧边界不一致")
    allowed = sorted(set(map(int,lengths.split(",")))) if lengths else []
    if any(t<=0 for t in allowed):
        raise ValueError("生成时长应为正整数毫秒")
    fps = job["fps"]
    takes = []
    for i,shot in enumerate(shots,1):
        first,last = shot["start_frame"],shot["end_frame"]
        count = last-first
        needed = max(shot["end"]-shot["start"],round(count*1000/fps))
        length = next((t for t in allowed if t>=needed),None) if allowed else needed
        if not length:
            raise ValueError(f"第 {i} 镜超过生成时长，请拆镜或放宽时长")
        ticks = [e["frame"]-first for e in shot["events"]]
        scene = plan["shots"][i-1]["scene"]
        prompt = shot["prompt"]
        if length!=shot["end"]-shot["start"]:
            prompt = (f"{plan['lock']} 单镜头，时长 {length/1000:g} 秒。{scene}\n"
                      +"\n".join(direct.ranges(shot,shot["start"])))
            if length>shot["end"]-shot["start"]:
                prompt += "\n余下时间保持收势，镜头不切换。"
        if count/fps < .4 and length>needed:
            prompt = (f"{plan['lock']} 单镜头，时长 {length/1000:g} 秒。{scene}\n"
                      +" ".join(e["action"] for e in shot["events"])+" 动作连贯，完成后保持。")
        takes.append(dict(id=i,file=f"{i:03}.mp4",start_frame=first,end_frame=last,role=shot["role"],
            generate_ms=length,events=ticks,source_ids=plan["shots"][i-1].get("source_ids",[]),
            review=count/fps<.4,prompt=prompt))
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        tmp = Path(td)
        studio.save(tmp/"story.json",plan)
        ready = deliver.deliver(Path(job["audio"]),work,tmp/"pack",plan=tmp/"story.json")
        folder = ready/"逐镜"
        folder.mkdir()
        for t in takes:
            (folder/f"{t['id']:03}.txt").write_text(t.pop("prompt")+"\n",encoding="utf8")
        studio.save(ready/"plan.json",plan)
        images = [p["image"] for p in job.get("cast",{}).get("people",[]) if "image" in p]+job["images"]
        if images:
            studio.save(ready/"参考顺序.json",[
                dict(number=i,name=Path(p).name,sha256=score.source_digest(Path(p)))
                for i,p in enumerate(images,1)])
        studio.save(ready/"takes.json",dict(project=score.source_digest(work/"project.json"),
                    track=[track[k] for k in ("source_sha256","source_start_ms","duration_ms")],
                    reference_hash=job.get("reference_hash"),
                    fps=fps,mode=job["mode"],assignments=cast,takes=takes,
                    audio_hash=score.source_digest(ready/"配乐.wav"),
                    plan_hash=score.source_digest(ready/"plan.json")))
        return mix_video.publish(ready,out)
