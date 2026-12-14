"""Select evidence for visual actions and review a plan locally. Times are clip-relative."""
import argparse
from bisect import bisect_right
import json
from pathlib import Path
import re
import subprocess
import wave

import direct
import dynamics
import mix_timing
import revision
import score
import subtitles


def evidence(work, track, basis):
    if basis == "manual":
        return []
    if basis == "onset":
        return track["onsets"]
    if basis == "phrase":
        review = subtitles.read_review(work, track)
        # A line carried over from before the excerpt has no new start at zero.
        starts = {r["ms"] for r in review.get("cues", track.get("lrc", []))}
        return [dict(ms=a) for a, _, _ in subtitles.cues(track, review) if a in starts]
    direct.require(basis == "bass", "未知落点来源")
    excerpt = work / "excerpt.wav"
    with wave.open(str(excerpt), "rb") as f:
        direct.require((f.getframerate(), f.getnchannels(), f.getsampwidth()) == (score.RATE, 1, 2)
                       and round(f.getnframes()*1000/score.RATE) == track["duration_ms"],
                       "分析音频格式或时长不匹配，请重新分析")
        pcm = f.readframes(f.getnframes())
        hits, _, levels = score.features(pcm)
    direct.require((hits, levels) == (track["onsets"], track["rms_250ms"]),
                   "分析音频与记录不匹配，请重新分析")
    return mix_timing.bass_hits(excerpt, reference_pcm=pcm)


def select(track, hits, basis, pins=(), gap_ms=1400, limit=6):
    """Maximize total strength under a spacing and count budget. Never move pinned cues."""
    duration = track["duration_ms"]
    direct.require(gap_ms > 0 and limit > 0, "间距和上限须为正整数")
    direct.require(all(type(t) is int and 0 <= t < duration for t in pins), "指定时刻应为片内整数毫秒")
    pins = sorted(set(pins))
    direct.require(len(pins) <= limit, "指定时刻超过数量上限，请增大 --limit")
    options = sorted((h for h in hits if 0 <= h["ms"] < duration
                      and all(abs(h["ms"]-t) >= gap_ms for t in pins)), key=lambda h:h["ms"])
    times = [h["ms"] for h in options]
    before = [bisect_right(times, t-gap_ms) for t in times]
    prev = [0.] * (len(times)+1)
    decisions = []
    for _ in range(min(len(times), limit-len(pins))):
        values = [0.]
        take = bytearray(len(times))
        for i, h in enumerate(options):
            include = prev[before[i]] + h.get("strength", 1)
            take[i] = include > values[-1]
            values.append(max(values[-1], include))
        decisions.append(take)
        if values == prev:
            break
        prev = values
    chosen = [dict(ms=t, basis="manual") for t in pins]
    i = len(times)
    for take in reversed(decisions):
        while i and not take[i-1]:
            i -= 1
        if not i:
            break
        chosen.append(dict(options[i-1], basis=basis))
        i = before[i-1]
    return sorted(chosen, key=lambda h:h["ms"])


DEPENDENCY = re.compile(r"同上|如前所述|(?:接|沿用|延续|参照|与|承接|同)?(?:上一?|前一?)(?:段|镜头|一镜|个镜头)|如前图|as before|previous (?:shot|clip)", re.I)
TIME = re.compile(r"\d+(?:\.\d+)?\s*(?:秒|毫秒|ms\b|seconds?\b)|(?<!\d)0\d?:[0-5]\d(?:\.\d+)?(?!\d)")
SEQUENCE = re.compile(r"接着|随后|紧接着|然后|继而|再(?:次|向|把|将|转|跳|抬|落|走|低|做)|最后")
MOVEMENT = re.compile(r"转身|跳起|跃起|落地|奔跑|蹲下|站起|起身|挥手|放下|回头|接住|抛出|抬手|退后|转圈")


def audit(plan, shots, anchors=()):
    """Advisory checks only. Never rewrite movement or retime an event."""
    notes, points, matches = [], [], []
    def warn(code, index, ms, message):
        notes.append(dict(code=code, shot=index, ms=ms, message=message))

    def inspect(text, index, ms, span=None):
        if DEPENDENCY.search(text):
            warn("reference", index, ms, "写明本镜可见的起始状态，避免引用其他片段")
        if TIME.search(text):
            warn("time", index, ms, "核对正文中的时间与自动生成的时间段")
        if span is not None and span < 1500 and (
                len(SEQUENCE.findall(text)) >= 2 or len(MOVEMENT.findall(text)) >= 3):
            warn("sequence", index, ms, "短区间含多次连续动作，考虑保留一个动作结果")

    inspect(plan["lock"], 1, 0)
    for index, (raw, shot) in enumerate(zip(plan["shots"], shots), 1):
        start = shot["start"]
        inspect(raw["scene"], index, start)
        for code, ms, message in revision.framing(plan["lock"], raw, shot):
            warn(code, index, ms, message)
        if index > 1:
            previous = plan["shots"][index-2].get("out_state", {})
            current = raw.get("in_state", {})
            direct.require(isinstance(previous, dict) and isinstance(current, dict),
                           "in_state 和 out_state 须为对象")
            for key in sorted(previous.keys() & current.keys()):
                if previous[key] != current[key]:
                    warn("continuity", index, start, f"前镜与本镜的「{key}」不同，核对转场意图")
        last = start
        frame = None
        for event in shot["events"]:
            ms = event["ms"]
            points.append((ms, index))
            inspect(event["action"], index, ms, ms-last)
            if frame == event["frame"]:
                warn("frame", index, ms, "两个动作落在同一帧")
            elif 0 < ms-last < 200:
                warn("short", index, ms, "动作区间不足 200 毫秒，核对是否有意快速变化")
            last, frame = ms, event["frame"]
        inspect(shot["ending"], index, shot["end"], shot["end"]-last)

    for anchor in anchors:
        target = anchor["ms"]
        ms, index = min(points, key=lambda p: abs(p[0]-target))
        matches.append(dict(target_ms=target, shot=index, event_ms=ms, delta_ms=ms-target))
        if anchor["basis"] == "manual" and ms != target:
            warn("pin", index, target, f"指定时刻没有对应动作，最近落点相差 {ms-target:+d} 毫秒")
    return dict(nearest_events=matches, warnings=notes)


def run(args):
    track = direct.read(args.work / "score.json")
    hits = evidence(args.work, track, args.basis)
    anchors = select(track, hits, args.basis, args.pin, args.gap_ms, args.limit)
    notes = []
    if not hits and args.basis != "manual":
        notes.append("没有该类候选，保留指定时刻，不补点")
    if any(b["ms"]-a["ms"] < args.gap_ms for a,b in zip(anchors, anchors[1:])):
        notes.append("指定时刻过近，已原样保留")
    if args.basis == "phrase" and any(b["ms"]-a["ms"] < 600 for a,b in zip(hits,hits[1:])):
        notes.append("字幕起点间隔不足 600 毫秒，复查是否只是排版换行")
    result = dict(duration_ms=track["duration_ms"], basis=args.basis, candidates=len(hits),
                  anchors=anchors, dynamics=dynamics.analyze(track), notes=notes)
    if args.basis == "onset" and result["dynamics"]["trends"] and any(
            h["strength"] < .1 for h in anchors if h["basis"]=="onset"):
        notes.append("存在持续渐变和微弱起音，优先考虑连续动作，复听后再按弱起音切镜")
    if args.plan:
        review = subtitles.read_review(args.work, track)
        context = subtitles.reviewed_score(track, subtitles.cues(track, review), review)
        plan = direct.read(args.plan)
        shots = direct.compile_plan(context, plan)
        result.update(audit(plan, shots, anchors))
        matched = [m["event_ms"] for m in result["nearest_events"]]
        if len(set(matched)) != len(matched):
            notes.append("多个目标共用最近动作，不能按多个动作计数，请逐一核对")
        if getattr(args, "compare", None):
            baseline = direct.read(args.compare)
            direct.compile_plan(context, baseline)
            result["revision"] = revision.compare(baseline, plan, args.pin)
            for change in result["revision"]:
                if change["status"] in ("missing", "moved", "no_baseline", "check_identity"):
                    notes.append(f"{change['target_ms']} 毫秒处需要复查动作身份或时间，见 revision")
    elif getattr(args, "compare", None):
        raise ValueError("--compare 需要同时指定 --plan 修订稿")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--basis", choices=["onset", "bass", "phrase", "manual"], required=True)
    parser.add_argument("--gap-ms", type=int, default=1400)
    parser.add_argument("--limit", type=int, default=6)
    parser.add_argument("--plan", type=Path, help="review this plan against the chosen times")
    parser.add_argument("--compare", type=Path, help="original plan to compare with --plan at pinned or all original events")
    parser.add_argument("--pin", type=int, action="append", default=[], help="fixed action time in ms, repeatable")
    parser.add_argument("--out", type=Path, help="create a new review JSON in the work directory")
    args = parser.parse_args()
    try:
        content = json.dumps(run(args), ensure_ascii=False, indent=2)
        if args.out:
            with args.out.open("x", encoding="utf8") as f:
                f.write(content+"\n")
        print(content)
    except (OSError, ValueError, KeyError, TypeError, wave.Error, EOFError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"分镜检查失败 / {exc}")
