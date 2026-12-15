"""Compare local visual plans against one brief and one timing basis. No automatic winner."""
import argparse
from difflib import SequenceMatcher
from itertools import combinations
import json
from pathlib import Path

import deliver
import direct
import direction
import revision
import subtitles


def story_links(plan, events, rows):
    """Bind a creator's interpretation to actual visible actions. Never require literal timing."""
    idea = plan.get("concept")
    if idea is None:
        return None
    direct.require(isinstance(idea,dict),"concept 须为对象")
    direct.check_text(idea,"motif","risk")
    links = idea.get("links")
    direct.require(isinstance(links,list) and len(links)>=2,"请至少写出意象的开始与变化")
    result = []
    for link in links:
        direct.check_text(link,"id","meaning")
        direct.require(link["id"] in events, f"意象指向不存在的事件 {link['id']}")
        event = events[link["id"]]
        direct.require(not result or result[-1]["ms"]<event["ms"],"意象事件需按完成时间排序且不可重复")
        item = dict(event,meaning=link["meaning"])
        if "cue" in link:
            cue = link["cue"]
            direct.require(type(cue) is int and 1<=cue<=len(rows),"意象引用的字幕序号不可用")
            a,b,_ = rows[cue-1]
            item.update(cue=cue,cue_ms=[a,b],offset_from_start_ms=event["ms"]-a)
        result.append(item)
    return dict(motif=idea["motif"],risk=idea["risk"],links=result)


def review_one(track, rows, plan, profile, pins, rhythm_only):
    shots = direct.compile_plan(track,plan)
    by_time,by_id = revision.index_events(plan)
    if not rows and track.get("instrumental") and any(s["role"]=="singer" for s in shots):
        raise ValueError("无人声选段中含主唱镜头，请核对版本")
    _,parts = deliver.prepare_parts(track,plan,shots,None,profile)
    warnings = direction.audit(plan,shots)["warnings"]
    missing = [t for t in pins if t not in by_time]
    actions = [subtitles.normalized(e["action"]) for e in by_time.values()]
    seen = {}
    for t,text in zip(by_time,actions):
        if text in seen:
            warnings.append(dict(code="repeat",ms=t,message=f"与 {seen[text]} 毫秒动作相同，检查有无刻意回环"))
        seen[text]=t
    result = dict(title=plan["title"],arc=plan["arc"],parts=parts,missing_ms=missing,
                  pinned_actions=[by_time[t] for t in pins if t in by_time],
                  opening=plan["shots"][0]["scene"],ending=shots[-1]["ending"],warnings=warnings)
    if not rhythm_only:
        result["concept"] = story_links(plan,by_id,rows)
    return result,actions


def compare(work,paths,profile=None,pins=(),rhythm_only=False):
    track = direct.read(work/"score.json")
    direct.require(len(paths)>=2,"请选择至少两份计划")
    direct.require(all(type(t) is int and 0<=t<track["duration_ms"] for t in pins),"锁定时间超出选段")
    pins = sorted(set(pins))
    # Always guard against leaking known lyrics, even when comparing rhythm alone.
    review = subtitles.read_review(work,track)
    rows = subtitles.cues(track,review)
    context = subtitles.reviewed_score(track,rows,review)
    context["instrumental"] = review.get("status")=="instrumental"
    results,actions = [],{}
    for i,path in enumerate(paths,1):
        item = dict(number=i,plan=path.name)
        try:
            plan = direct.read(path)
            if not isinstance(plan,dict):
                raise ValueError("计划须为 JSON 对象")
            item["title"] = plan.get("title")
            data,texts = review_one(context,rows,plan,profile,pins,rhythm_only)
            item.update(data)
            item["status"] = "revise" if data["missing_ms"] else "review"
            actions[i] = texts
        except (ValueError,KeyError,TypeError,AttributeError,IndexError) as exc:
            item.update(status="invalid",error=str(exc))
        results.append(item)
    pairs = []
    for a,b in combinations(actions,2):
        x,y = actions[a],actions[b]
        common = len(set(x)&set(y))
        ratio = SequenceMatcher(None,"|".join(x),"|".join(y),autojunk=False).ratio()
        pairs.append(dict(plans=[a,b],same_actions=common,text_similarity=round(ratio,3),
                          check_reuse=ratio>=.8 or common>=.75*min(len(x),len(y))))
    return dict(duration_ms=track["duration_ms"],source_start_ms=track["source_start_ms"],
                plans=results,pairs=pairs)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work",type=Path)
    parser.add_argument("plans",type=Path,nargs="+")
    parser.add_argument("--profile",type=Path)
    parser.add_argument("--pin",type=int,action="append",default=[])
    parser.add_argument("--rhythm-only",action="store_true")
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    try:
        limits=direct.read(args.profile) if args.profile else None
        if args.profile and not isinstance(limits,dict):
            raise ValueError("生成限制须为 JSON 对象")
        result=compare(args.work,args.plans,limits,args.pin,args.rhythm_only)
        content=json.dumps(result,ensure_ascii=False,indent=2)
        if args.out:
            with args.out.open("x",encoding="utf8") as out:
                out.write(content+"\n")
        else:
            print(content)
        if not any(p["status"]=="review" for p in result["plans"]):
            raise SystemExit("暂无满足全部硬性条件的方案，请查看比较结果")
    except (OSError,ValueError,KeyError,TypeError) as exc:
        raise SystemExit(f"创意检查失败 / {exc}")
