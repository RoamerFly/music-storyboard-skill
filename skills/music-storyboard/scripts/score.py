"""Offline analysis of a selected music excerpt. Python 3.10+, FFmpeg."""
import argparse
import array
import hashlib
import json
import math
import re
import statistics
import subprocess
import sys
import wave
from pathlib import Path

RATE = 16000
HOP = RATE // 100


def source_digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def lyrics(path, start, length):
    if not path:
        return [], ""
    raw = path.read_text(encoding="utf-8-sig")
    tag = re.compile(r"\[(\d+):(\d{1,2})(?:[.:](\d{1,3}))?\]")
    off = re.search(r"\[offset:([+-]?\d+)\]", raw, re.I)
    offset = int(off[1]) if off else 0
    lines = []
    for line in raw.splitlines():
        words = tag.sub("", line).strip()
        for m, s, frac in tag.findall(line):
            t = (int(m)*60+int(s))*1000+int(frac.ljust(3, "0"))-offset-start
            if t < length:
                lines.append(dict(ms=t, text=words))
    lines.sort(key=lambda x: x["ms"])
    prior = [x for x in lines if x["ms"] < 0]
    return (prior[-1:] + [x for x in lines if x["ms"] >= 0],
            "" if tag.search(raw) else raw.strip())


def features(raw):
    data = array.array("h", raw)
    if sys.byteorder != "little":
        data.byteswap()
    energy, flux = [], []
    prev = (0, 0)
    for i in range(0, len(data), HOP):
        w = data[i:i+HOP]
        rms = math.sqrt(sum(x*x for x in w)/len(w))
        edge = math.sqrt(sum((x-y)**2 for x, y in zip(w, w[1:]))/len(w))
        energy.append(rms)
        flux.append(sum(max(0, a-b) for a, b in zip((rms, edge), prev)))
        prev = (rms, edge)
    floor = max(30, max(flux)*0.06, statistics.median(flux)*3.5)
    peaks = []
    for i in sorted(range(len(flux)), key=flux.__getitem__, reverse=True):
        if flux[i] < floor:
            break
        if all(abs(i-j) >= 14 for j in peaks):
            peaks.append(i)
    peaks.sort()
    # Estimate one dominant repetition period, never extrapolate beat times.
    p = [0.] * len(flux)
    for i in peaks:
        p[i] = math.sqrt(flux[i]/max(flux))
    def support(lag):
        return sum(p[i]*sum(x*y for x,y in zip(p[i+lag-2:i+lag+3], (.25,.65,1,.65,.25))) for i in peaks)/max(1, sum(x*x for x in p))
    best = max(range(32, 101), key=support)
    bpm = round(6000/best, 1) if len(peaks) >= 5 and support(best) >= .48 else None
    hits = [dict(ms=i*10, strength=round(p[i]**2, 3)) for i in peaks]
    scale = max(1, max(energy))
    levels = [round(statistics.mean(energy[i:i+25])/scale, 3) for i in range(0, len(energy), 25)]
    return hits, bpm, levels


def analyze(audio, out, start=0, length=15000, lrc=None, brief="", fps=24):
    if start < 0 or not 500 <= length <= 180000 or not 1 <= fps <= 120:
        raise ValueError("检查起点、长度（500–180000 ms）和帧率（1–120）")
    if not audio.is_file():
        raise FileNotFoundError(audio)
    raw = subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-i", str(audio.resolve()),
        "-ss", str(start/1000), "-t", str(length/1000), "-vn", "-ac", "1",
        "-ar", str(RATE), "-f", "s16le", "pipe:1"])
    requested = length
    length = round(len(raw)*500/RATE)
    if length < 500:
        raise ValueError("片段太短或起点超出音频范围")
    lines, text = lyrics(lrc, start, length)
    hits, bpm, levels = features(raw)
    score = dict(version=1, source=audio.name, source_sha256=source_digest(audio), source_start_ms=start,
                 requested_ms=requested, duration_ms=length, fps=fps, brief=brief, tempo_hint_bpm=bpm,
                 onsets=hits, rms_250ms=levels, lrc=lines, untimed_text=text)
    out.mkdir(parents=True, exist_ok=True)
    preview = out/"excerpt.wav"
    if audio.resolve() in [preview.resolve(), (out/"score.json").resolve()]:
        raise ValueError("请选择独立输出目录")
    with wave.open(str(preview), "wb") as w:
        w.setparams((1, 2, RATE, 0, "NONE", ""))
        w.writeframes(raw)
    (out/"score.json").write_text(json.dumps(score, ensure_ascii=False, indent=2), encoding="utf8")
    return score


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("audio", type=Path)
    a.add_argument("out", type=Path)
    a.add_argument("--start", type=int, default=0, help="source start in ms")
    a.add_argument("--length", type=int, default=15000, help="length in ms")
    a.add_argument("--lrc", type=Path)
    a.add_argument("--brief", default="")
    a.add_argument("--fps", type=int, default=24)
    s = analyze(**vars(a.parse_args()))
    print(s["duration_ms"], "ms |", len(s["onsets"]), "onsets | BPM hint", s["tempo_hint_bpm"])
