"""Apply reviewed visual edits only. Preserve the original actions' IDs and clock."""
import argparse
from copy import deepcopy
from pathlib import Path
import tempfile

import cut_review
import direct
import score
import subtitles


def revise(plan, edits):
    if not isinstance(edits, list):
        raise ValueError("改稿清单须为数组")
    result = deepcopy(plan)
    sections = result["sections"] if "sections" in result else [result]
    seen = set()
    for n, item in enumerate(edits,1):
        label = f"第 {n} 项"
        allowed = {"section","shot","field","event","before","after"}
        direct.require(isinstance(item,dict) and set(item)<=allowed, label+" 有未知字段")
        i,j = item.get("section",1),item.get("shot")
        direct.require(type(i) is int and 1<=i<=len(sections),label+" 乐段编号无效")
        shots = sections[i-1]["shots"]
        direct.require(type(j) is int and 1<=j<=len(shots),label+" 镜号无效")
        target = shots[j-1]
        field,k = item.get("field"),item.get("event")
        direct.require(field in ("action","scene","ending"),label+" 仅能修改可见动作、开场和收势")
        if field=="action":
            direct.require(type(k) is int and 1<=k<=len(target["events"]),label+" 动作编号无效")
            target = target["events"][k-1]
        else:
            direct.require("event" not in item,label+" 非动作字段不能指定动作编号")
        key = (i,j,field,k)
        direct.require(key not in seen,label+" 重复修改同一位置")
        seen.add(key)
        before = target.get(field,"保持最后的构图和姿态。")
        direct.require(item.get("before")==before,label+" 与原文不符，请复查版本")
        after = direct.visual_text(item,"after")
        direct.require(before!=after,label+" 未改变原文")
        target[field] = after
    return result


def run(audio, work, plan_file, out, edits=None, profile=None):
    plan = direct.read(plan_file)
    full = "sections" in plan
    track = direct.read(work/("full-score.json" if full else "score.json"))
    direct.require(audio.name==track["source"] and score.source_digest(audio)==track.get("source_sha256"),
                   "原录音与工程摘要不符")
    direct.require(track["duration_ms"]==track.get("requested_ms",track["duration_ms"]),"选段长度不足")
    record = subtitles.read_review(work,track)
    cues = subtitles.cues(track,record)
    track = subtitles.reviewed_score(track,cues,record)
    track["instrumental"] = record.get("status")=="instrumental"
    cfg = direct.read(profile) if profile else {}
    direct.require(isinstance(cfg,dict),"限制文件应为 JSON 对象")
    original = cut_review.audit(track,plan,{})[1]
    changes = direct.read(edits) if edits else []
    draft = revise(plan,changes)
    files,review = cut_review.audit(track,draft,cfg)
    def clock(rows):
        return [(r.get("section"),r["shot"],r["field"],r["start_ms"],r["end_ms"]) for r in rows]
    direct.require(clock(original["motion"])==clock(review["motion"]),"改稿时刻变化")
    actions = sum(r["field"].startswith("event-") for r in review["motion"])
    ready = not review["warnings"]
    report = dict(review,status="review" if ready else "revise",duration_ms=track["duration_ms"],
                  source_start_ms=track["source_start_ms"],actions=actions,changes=changes,
                  original_warnings=original["warnings"],subtitle_lines=len(cues))
    direct.require(not out.exists() and not out.is_symlink(),"请另选新的复核目录")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)/"result"
        folder.mkdir()
        direct.save(folder/"review.json",report)
        if ready:
            direct.save(folder/"candidate.json",draft)
            for name,text in files.items():
                (folder/name).write_text(text,encoding="utf8",newline="\n")
        folder.rename(out)
    return report


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("audio","work","plan","out"):
        parser.add_argument(key,type=Path)
    parser.add_argument("--edits",type=Path)
    parser.add_argument("--profile",type=Path)
    args = parser.parse_args()
    try:
        result = run(args.audio,args.work,args.plan,args.out,args.edits,args.profile)
        print(result["status"],result["actions"],"个动作",len(result["warnings"]),"项提示")
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        raise SystemExit(f"动作复核失败 / {exc}")
