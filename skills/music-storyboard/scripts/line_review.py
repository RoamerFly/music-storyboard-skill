"""Compare lyric line breaks without inventing cue or word times."""
import argparse
from difflib import SequenceMatcher
import json
from pathlib import Path

import direct
import subtitles


def occurrences(groups, words):
    """Match a normalized phrase across contiguous timestamp groups, one variant per group."""
    phrase = "".join(words)
    if len(phrase) < 6:
        return []
    times = sorted(groups)
    alternatives = [{subtitles.normalized(t) for t in groups[ms]}-{""} for ms in times]
    hits = []
    for i, t in enumerate(times):
        offsets = {0}
        for j in range(i, len(times)):
            offsets = {k+len(v) for k in offsets for v in alternatives[j] if phrase.startswith(v,k)}
            if len(phrase) in offsets:
                hits.append(dict(start_ms=t, groups=j-i+1))
                break
            if not offsets:
                break
    return hits


def compare(rows, lines, duration):
    """Only report time boundaries already present in the timed text."""
    ref = [subtitles.normalized(s) for s in lines]
    ref = [s for s in ref if s]
    if not ref:
        raise ValueError("缺少参考歌词")
    timed = [(a,b,subtitles.normalized(t)) for a,b,t in rows if subtitles.normalized(t)]
    starts, ends, positions = {}, {}, []
    cursor = 0
    for a,b,t in timed:
        starts[cursor] = a
        positions.append(cursor)
        cursor += len(t)
        ends[cursor] = b
    actual = "".join(t for _,_,t in timed)
    expected = "".join(ref)
    matches, issues = [], []
    # Sequence matching localizes differences. Repeated omissions may have several placements.
    for op,i,j,u,v in SequenceMatcher(None, expected, actual, autojunk=False).get_opcodes():
        if op == "equal":
            matches.append((i,j,u))
            continue
        before = max((ends[k] for k in ends if k<=u), default=0)
        after = min((starts[k] for k in starts if k>=v), default=duration)
        kind = {"delete":"missing","insert":"extra","replace":"different"}[op]
        issues.append(dict(kind=kind, reference_chars=[i,j], timed_chars=[u,v],
                           listen_ms=[max(0,before-500),min(duration,after+500)]))
    result = []
    offset = 0
    seen = {}
    for number, word in enumerate(ref,1):
        end = offset+len(word)
        item = dict(line=number, start_ms=None, end_ms=None)
        span = next(((u+offset-i,u+end-i) for i,j,u in matches if i<=offset and end<=j),None)
        if not span:
            item["status"] = "check_text"
        else:
            a,b = span
            item.update(start_ms=starts.get(a), end_ms=ends.get(b))
            cuts = [starts[k] for k in positions if a<k<b]
            if cuts:
                item["internal_starts_ms"] = cuts
            if a not in starts or b not in ends:
                item["status"] = "check_split"
                item["listen_ms"] = [starts[max(k for k in starts if k<=a)],
                                     ends[min(k for k in ends if k>=b)]]
            else:
                item["status"] = "merged" if cuts else "same"
        seen.setdefault(word,[]).append(item)
        result.append(item)
        offset = end
    for word, group in seen.items():
        if expected.count(word) != actual.count(word) and max(expected.count(word), actual.count(word))>1:
            for item in group:
                item.update(status="ambiguous_repeat", start_ms=None, end_ms=None)
                item.pop("internal_starts_ms", None)
                item["listen_ms"] = [0,duration]
    return dict(same_text=expected==actual, timed_lines=len(timed), reference_lines=result,
                differences=issues, note="时间沿用输入。缺字和重复位置为候选，请复听，勿均分行内时间。")


def review(work, reference, full=False):
    track = direct.read(work/("full-score.json" if full else "score.json"))
    record = subtitles.read_review(work,track)
    if record.get("status") == "instrumental":
        raise ValueError("纯音乐无需核对唱词")
    # A stored reference mismatch must not block diagnosis. Never confer verified status here.
    rows = subtitles.cues(track,dict(record,status="unverified"))
    report = compare(rows,reference.read_text(encoding="utf-8-sig").splitlines(),track["duration_ms"])
    return dict(source_start_ms=track["source_start_ms"], duration_ms=track["duration_ms"],
                lyrics_status="unverified", **report)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("reference", type=Path, help="plain UTF-8 text, one line per phrase")
    p.add_argument("--full", action="store_true")
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    try:
        text = json.dumps(review(args.work,args.reference,args.full), ensure_ascii=False, indent=2)
        if args.out:
            with args.out.open("x", encoding="utf8") as f:
                f.write(text+"\n")
        else:
            print(text)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        raise SystemExit(f"分行核对失败 / {exc}")
