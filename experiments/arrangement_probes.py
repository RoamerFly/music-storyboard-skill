"""Small deterministic audio fixtures for music-storyboard. No recordings required."""
import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/music-storyboard/scripts"))
import direction
import dynamics
import score


def synth(name, t):
    def tone(f):
        return math.sin(math.tau*f*t)
    if name == "swell":
        return (.12+.72*(1-abs(t-8)/8))*tone(440)
    if name == "space":
        return 0 if 6 <= t < 8 else .3*tone(440)
    if name == "steady":
        return .3*tone(440)
    if name == "kicks":
        return .65*tone(80) if t%.5 < .1 else 0
    if name == "faint":
        return .3*tone(800)+(.003*tone(80) if t%.5 < .1 else 0)
    if name == "busy":
        return .5*tone(1400) if t%.25 < .1 else 0
    raise ValueError(name)


def probe(work, name):
    audio = work/"sample.wav"
    with wave.open(str(audio),"wb") as f:
        f.setparams((1,2,16000,0,"NONE",""))
        for sec in range(16):
            values = (round(30000*synth(name, sec+i/16000)) for i in range(16000))
            f.writeframes(struct.pack("<16000h",*values))
    track = score.analyze(audio,work,length=16000)
    bass = direction.evidence(work,track,"bass")
    report = dynamics.analyze(track)
    return dict(case=name, onsets=len(track["onsets"]), bass=len(bass),
                selected=len(direction.select(track,track["onsets"],"onset")),
                quiet=[s for s in report["spans"] if s["kind"]=="quiet"],
                trends=report["trends"], changes=len(report["changes"]))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        for name in ("steady","swell","space","kicks","faint","busy"):
            print(json.dumps(probe(Path(temp),name)))
