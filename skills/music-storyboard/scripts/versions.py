"""Locate possible recurrences of a reviewed excerpt. Never overwrite timing evidence."""
import argparse
import json
from pathlib import Path
import subprocess

import direct
import line_review
import score
import subtitles

HOP = 50


def pitch_frames(path, start=0, length=None):
    """Overlapping 100 ms windows, binned by pitch class at 50 ms intervals."""
    import numpy as np

    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path.resolve()),
           "-map", "0:a:0", "-vn", "-ss", str(start/1000)]
    if length is not None:
        cmd.extend(["-t", str(length/1000)])
    raw = subprocess.check_output(cmd + ["-ar", "8000", "-ac", "1", "-f", "s16le", "pipe:1"])
    samples = np.frombuffer(raw, dtype="<i2")
    if len(samples) < 400:
        raise ValueError("音轨太短")
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(samples, 200), 800)[::400]
    hz = np.fft.rfftfreq(2048, 1/8000)
    keep = (hz >= 105) & (hz <= 1800)
    pitch = 12*np.log2(hz[keep]/440)
    distance = (pitch[:, None]-np.arange(12)+6) % 12 - 6
    weights = np.maximum(0, 1-np.abs(distance))
    window = np.hanning(800)
    result = []
    for offset in range(0, len(frames), 512):
        spectrum = abs(np.fft.rfft(frames[offset:offset+512]*window, 2048))[:, keep]
        bins = spectrum @ weights
        bins -= bins.mean(axis=1, keepdims=True)
        result.append(bins / np.maximum(1000, np.linalg.norm(bins, axis=1, keepdims=True)))
    return np.concatenate(result), round(len(samples)/8)


def stretch(reference, count):
    import numpy as np

    points = (np.arange(count)+.5)*len(reference)/count-.5
    return np.stack([np.interp(points, np.arange(len(x)), x) for x in reference.T], axis=1)


def search(reference, target, length, duration, exclude=None):
    """Normalized circular pitch correlation at different durations, then local refinement."""
    import numpy as np

    if length < 4000 or len(reference) < 80:
        raise ValueError("相似段检索至少需要 4 秒选段")
    if np.var(reference, axis=0).sum() < .02:
        return []
    size = len(target)
    # Circular correlation wraps in pitch only. Discard time lags that wrap.
    fft = np.fft.rfft2(target)
    sums = np.vstack([np.zeros(12), target.cumsum(axis=0)])
    power = np.r_[0, np.cumsum((target**2).sum(axis=1))]
    coarse = []
    for n in sorted({round(len(reference)*r/40) for r in range(32,49)}):
        if n > size:
            continue
        ref = stretch(reference, n)
        ref -= ref.mean(axis=0)
        norm = np.linalg.norm(ref)
        if norm < 1e-6:
            continue
        spec = np.fft.rfft2(ref, s=target.shape, axes=(0,1))
        dot = np.fft.irfft2(fft*spec.conj(), s=target.shape, axes=(0,1))[:size-n+1]
        energy = power[n:]-power[:-n]-((sums[n:]-sums[:-n])**2).sum(axis=1)/n
        corr = dot / (norm*np.sqrt(np.maximum(energy, n*.02)))[:, None]
        best = corr.max(axis=1)
        accepted = []
        for i in np.argsort(-best):
            if best[i] < .38 or len(accepted) == 8:
                break
            i = int(i)
            if exclude is not None and i*HOP < exclude+length and (i+n)*HOP > exclude:
                continue
            if any(abs(i-k) < n//2 for k in accepted):
                continue
            accepted.append(i)
            coarse.append((float(best[i]), i, n, int(corr[i].argmax())))
    peaks = []
    def similarity(x, y):
        return float((x*y).sum()/max(1e-8, np.linalg.norm(x)*np.linalg.norm(y)))
    for _, i, n, key in sorted(coarse, reverse=True):
        if any(abs(i*HOP-h[1]) < length*.6 for h in peaks):
            continue
        best = None
        margin = max(1, round(len(reference)/80))
        for m in range(max(round(len(reference)*.8), n-margin),
                       min(size, round(len(reference)*1.2), n+margin)+1):
            ref = np.roll(stretch(reference, m), key, axis=1)
            ref -= ref.mean(axis=0)
            for j in range(max(0, i-margin), min(i+margin, size-m)+1):
                a, b = j*HOP, (j+m)*HOP
                if b > duration or (exclude is not None and a < exclude+length and b > exclude):
                    continue
                clip = target[j:j+m]
                clip = clip-clip.mean(axis=0)
                value = similarity(ref, clip)
                if value < .45 or (best and value <= best[0]):
                    continue
                edges = [k*m//4 for k in range(5)]
                weakest = min(similarity(ref[u:v], clip[u:v]) for u,v in zip(edges,edges[1:]))
                best = value, a, b, key, weakest
        if best:
            peaks.append(best)
    # Validate the peak itself. A rejected partial match must not drift until it passes.
    hits = []
    for value,a,b,key,weakest in sorted(peaks, reverse=True):
        if weakest < max(.3, .6*value):
            continue
        if any(a < h["end_ms"] and b > h["start_ms"] for h in hits):
            continue
        hits.append(dict(start_ms=a, end_ms=b, similarity=round(value,4),
                         weakest_quarter=round(weakest,4),
                         duration_ratio=round((b-a)/length,5), semitones=(key+6)%12-6))
        if len(hits)==3:
            break
    return hits


def crosscheck(hits, track, work, target_work, digest):
    full = direct.read(target_work/"full-score.json")
    direct.require(full.get("source_sha256")==digest and full["source_start_ms"]==0,
                   "目标字幕工程与目标录音不匹配")
    record = subtitles.read_review(target_work,full)
    target_rows = subtitles.cues(full,record)
    source_rows = subtitles.cues(track,subtitles.read_review(work,track))
    phrase = [subtitles.normalized(t) for _,_,t in source_rows]
    groups = {a:[text] for a,_,text in target_rows}
    matches = line_review.occurrences(groups,phrase)
    for hit in hits:
        hit["lyrics"] = "unknown"
        if not source_rows or len("".join(phrase)) < 6:
            continue
        first = hit["start_ms"]+round(source_rows[0][0]*hit["duration_ratio"])
        nearby = [m for m in matches if abs(m["start_ms"]-first)<=600]
        if nearby:
            hit["lyrics"] = "same_text"
            hit["phrase_starts_ms"] = [m["start_ms"] for m in nearby]
        elif any(abs(t-first)<=600 for t in groups):
            hit["lyrics"] = "check_difference"
    return record.get("status","unverified")


def compare(source, work, target=None, plan=None, target_work=None):
    track = direct.read(work/"score.json")
    digest = score.source_digest(source)
    direct.require(track["source"] == source.name and track.get("source_sha256") == digest,
                   "原录音摘要不符，请使用建立选段的原文件")
    start, length = track["source_start_ms"], track["duration_ms"]
    target = target or source
    other = score.source_digest(target) if target != source else digest
    ref, actual = pitch_frames(source, start, length)
    direct.require(abs(actual-length) <= 1, "原选段时长不符")
    frames, duration = pitch_frames(target)
    hits = search(ref, frames, length, duration, start if digest == other else None)
    lyrics_status = None
    if target_work:
        lyrics_status = crosscheck(hits, track, work, target_work, other)
    if plan is not None:
        shots = direct.compile_plan(track, direct.read(plan))
        for hit in hits:
            if target_work and hit["lyrics"] != "same_text":
                continue
            a, span = hit["start_ms"], hit["end_ms"]-hit["start_ms"]
            hit["review_actions"] = [
                dict(shot=i, event=k, clip_ms=e["ms"], source_ms=e["source_ms"],
                     estimated_target_ms=a+round(span*e["ms"]/length))
                for i, shot in enumerate(shots,1) for k,e in enumerate(shot["events"],1)]
    state = "review" if hits else "no_candidate"
    if target_work and hits and not any(h["lyrics"]=="same_text" for h in hits):
        state = "no_text_match"
    return dict(source_sha256=digest, target_sha256=other, same_file_content=digest==other,
                target_lyrics_status=lyrics_status,
                source_start_ms=start, duration_ms=length, target_duration_ms=duration,
                status=state, candidates=hits,
                note="候选仅供复听。动作按整段比例估算，不能直接套用字幕或动作时间。")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("work", type=Path)
    p.add_argument("--target", type=Path)
    p.add_argument("--target-work", type=Path, help="optional full-song target project for lyric comparison")
    p.add_argument("--plan", type=Path)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    try:
        report = compare(args.source, args.work, args.target, args.plan, args.target_work)
        data = json.dumps(report, ensure_ascii=False, indent=2)
        if args.out:
            with args.out.open("x", encoding="utf8") as f:
                f.write(data+"\n")
        else:
            print(data)
    except ImportError:
        raise SystemExit("变速与转调检索需要本地 NumPy")
    except (OSError, ValueError, TypeError, KeyError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"版本比较失败 / {exc}")
