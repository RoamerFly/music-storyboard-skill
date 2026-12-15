"""Reproducible synthetic benchmark for version search. Requires NumPy and FFmpeg."""
import json
from pathlib import Path
import sys
import tempfile
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/music-storyboard/scripts"))
import versions


def melody(notes, ratio=1, shift=0):
    n = round(3200*ratio)
    t = np.arange(n)/8000
    env = np.sin(np.pi*t/t[-1])**.45
    return np.concatenate([env * np.sin(2*np.pi*330*2**((x+shift)/12)*t) for x in notes])


def encode(path, signal):
    with wave.open(str(path), "wb") as out:
        out.setparams((1,2,8000,0,"NONE",""))
        out.writeframes((signal*13000).astype("<i2").tobytes())
    return versions.pitch_frames(path)


def run(folder, seed=None):
    holdout = seed is not None
    notes = np.array([0,2,5,4,7,11,9,7,4,5,2,0,3,6,1,0,8,10,1,5])
    if holdout:
        notes = np.random.default_rng(seed).integers(-5, 9, size=20)
    ref, length = encode(folder/"ref.wav", melody(notes))
    gap_ms = 1023 if holdout else 1000
    gap = np.zeros(gap_ms*8)
    seq, truth = [], []
    for r in ((.835,.935,1.015,1.0675,1.165) if holdout else (.8,.9,1.,1.1,1.2)):
        for k in ((-4,-3,0,1,4) if holdout else (-5,-2,0,2,5)):
            seq.extend([gap,melody(notes,r,k)])
            truth.append((round(sum(map(len, seq[:-1]))/8),round(length*r),k))
    # Each search is scoped to a known region so the three-result limit cannot hide misses.
    rng = np.random.default_rng(12)
    for _ in range(5):
        seq.extend([gap,melody(rng.permutation(notes)),gap,
                    melody(np.r_[notes[:13],rng.permutation(notes[13:])])])
    signal = np.concatenate(seq)
    if holdout:
        signal += rng.normal(0,.035,len(signal))
    frames, _ = encode(folder/"cases.wav", signal)
    correct, false_hits, errors, missed = 0, 0, [], []
    regions = truth+[(truth[-1][0]+truth[-1][1]+gap_ms+i*(gap_ms+length),length,None)
                     for i in range(10)]
    for start, span, key in regions:
        base = (start-gap_ms)//50
        region = frames[base:(start+span)//50]
        expected = start-base*50
        hits = versions.search(ref,region,length,span+expected)
        match = [h for h in hits if key is not None and h["semitones"]==key
                 and abs(h["start_ms"]-expected)<=100 and abs(h["end_ms"]-span-expected)<=100]
        false_hits += len(hits)-bool(match)
        if match:
            correct += 1
            errors.append(max(abs(match[0]["start_ms"]-expected),abs(match[0]["end_ms"]-span-expected)))
        elif key is not None:
            missed.append([span,key])
    return dict(positives=len(truth), negatives=len(regions)-len(truth), correct=correct,
                missed=missed, false_hits=false_hits, max_boundary_error_ms=max(errors,default=None))


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        results = [run(Path(tmp), seed) for seed in (None,752,*range(860,870))]
        for group in (results[:2],results[2:]):
            print(json.dumps(dict(positives=sum(r["positives"] for r in group),
                                  negatives=sum(r["negatives"] for r in group),
                                  missed=sum(len(r["missed"]) for r in group),
                                  false_hits=sum(r["false_hits"] for r in group),
                                  max_error_ms=max(r["max_boundary_error_ms"] or 0 for r in group))))
        if results[0]["missed"] or results[0]["false_hits"]:
            raise SystemExit(1)
