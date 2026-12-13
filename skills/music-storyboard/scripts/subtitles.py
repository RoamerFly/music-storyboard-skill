"""Validate a local lyric review and render clip-relative UTF-8 SubRip subtitles."""
import argparse
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit


def normalized(text):
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", text)).casefold()


def timestamp(ms):
    seconds, millis = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def read_review(work, score):
    path = work / "lyrics-review.json"
    if not path.exists():
        return {}
    review = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(review, dict):
        raise ValueError("歌词核对记录格式错误")
    for key in ("source", "source_start_ms", "duration_ms"):
        if review.get(key) != score[key]:
            raise ValueError(f"歌词核对记录的 {key} 与选段不符，请重新核对版本及选段")
    return review


def cues(score, review):
    duration = score["duration_ms"]
    status = review.get("status", "unverified")
    if status == "instrumental":
        return []
    if status not in ("official", "platform", "unverified"):
        raise ValueError("未知歌词核对状态")
    rows = review.get("cues", score.get("lrc", []))
    if not isinstance(rows, list):
        raise ValueError("字幕需按时间排列为数组")
    selected = []
    for row in rows:
        if (not isinstance(row, dict) or type(row.get("ms")) is not int
                or not isinstance(row.get("text"), str)):
            raise ValueError("字幕需要整数 ms 和文本 text")
        start = row["ms"]
        end = row.get("end_ms")
        if end is not None and (type(end) is not int or end <= start):
            raise ValueError("字幕结束时间必须晚于开始时间")
        # A negative LRC entry is context only unless a known end crosses zero.
        if start >= duration or (start < 0 and (end is None or end <= 0)):
            continue
        start = max(0, start)
        text = " ".join(row["text"].split())
        if selected and selected[-1][0] >= start:
            if selected[-1] == (start, end, text):
                continue
            raise ValueError("同一时刻存在不同歌词或顺序错误，请校对选段")
        selected.append((start, end, text))
    result = []
    for i, (start, end, text) in enumerate(selected):
        following = selected[i+1][0] if i+1 < len(selected) else duration
        stop = following if end is None else min(end, duration)
        if stop > following:
            raise ValueError("相邻字幕重叠，请调整 end_ms")
        if text:
            result.append((start, stop, text))
    if status in ("official", "platform"):
        url = urlsplit(review.get("source_url",""))
        if url.scheme not in ("https","http") or not url.hostname:
            raise ValueError("已核对歌词需记录实际来源页面")
        target = normalized(review.get("reference_text",""))
        if not target or normalized("".join(x[2] for x in result)) != target:
            raise ValueError("字幕与参考歌词有字词差异，请核对版本、重复段及选段边界")
    return result


def reviewed_score(score, rows, review=None):
    """Retain untimed source text if timing is pending, except for instrumentals."""
    if not rows and (review or {}).get("status") != "instrumental":
        return dict(score, lrc=[])
    return dict(score, lrc=[dict(ms=a, end_ms=b, text=text) for a,b,text in rows],
                untimed_text="")


def render(rows):
    return "".join(f"{n}\n{timestamp(a)} --> {timestamp(b)}\n{text}\n\n"
                   for n, (a,b,text) in enumerate(rows,1))


def write_srt(path, rows):
    if not rows:
        return
    with path.open("x", encoding="utf-8", newline="\r\n") as file:
        file.write(render(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--out", type=Path, help="create a new SRT only, never overwrite")
    args = parser.parse_args()
    try:
        score = json.loads((args.work/"score.json").read_text(encoding="utf-8-sig"))
        review = read_review(args.work, score)
        rows = cues(score, review)
        if args.out and not rows:
            raise ValueError("没有可用的选段歌词时间，未生成空字幕")
        if args.out:
            write_srt(args.out, rows)
        print(review.get("status", "unverified"), len(rows), "cues")
        print(render(rows))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"字幕检查失败 / {exc}")
