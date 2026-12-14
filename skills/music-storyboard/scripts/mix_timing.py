"""Clip-relative audio analysis and quantization. No network or ML dependencies."""
import array
import math
import statistics
import subprocess
import sys

import wave

import score
from mix_video import ff


def prepare(args, wav):
    """Use the same decoded samples for analysis and final audio, including full tracks."""
    if args.start < 0 or (args.length is not None and args.length < 500):
        raise ValueError("检查原曲入点和时长，最短 500 ms")
    length = None if args.full else (args.length or 15000)
    limit = [] if length is None else ["-t", str(length/1000)]
    ff("-ss", str(args.start/1000), "-i", args.audio.resolve(), *limit, "-vn", "-map_metadata",
       "-1", "-ac", 2, "-ar", 48000, "-c:a", "pcm_s16le", wav)
    with wave.open(str(wav),"rb") as src:
        duration = round(1000*src.getnframes()/src.getframerate())
    if duration < 500 or (args.length is not None and duration != args.length):
        raise ValueError("音源不足指定时长，请调整起点或长度")
    if length and duration < length:
        print(f"按实际可用时长 {duration} ms 剪辑")
    raw = subprocess.check_output(["ffmpeg","-v","error","-nostdin","-i",str(wav),
                                   "-ac","1","-ar","16000","-f","s16le","pipe:1"])
    hits,bpm,levels = score.features(raw)
    lines,_ = score.lyrics(args.lrc,args.start,duration)
    return dict(source=args.audio.name,source_start_ms=args.start,duration_ms=duration,
                onsets=hits,tempo_hint_bpm=bpm,rms_250ms=levels,lrc=lines)


def bass_hits(audio, *, reference_pcm=None):
    # Two cascaded low-pass stages emphasize kick attacks over hats and vocals.
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i",str(audio.resolve()), "-vn",
           "-ac", "1", "-ar", "16000","-af", "highpass=f=32,lowpass=f=145,lowpass=f=145"]
    raw = subprocess.check_output(cmd + ["-f", "s16le", "pipe:1"])
    samples = array.array("h", raw)
    if sys.byteorder != "little":
        samples.byteswap()
    level = [math.sqrt(sum(x*x for x in samples[i:i+160])/160)
             for i in range(0, len(samples), 160)]
    # Compare a short attack with the preceding 80 ms, suppressing bass sustain.
    attacks = [max(0, sum(level[i:i+3])/3-max(level[max(0,i-8):i] or [0]))
               for i in range(len(level))]
    if reference_pcm is not None:
        # For direction.py the original mono 16 kHz samples are already available.
        # Reject filter ringing from sharp, predominantly high-frequency attacks.
        full = array.array("h", reference_pcm)
        if sys.byteorder != "little":
            full.byteswap()
        if len(full) != len(samples):
            raise ValueError("低频检测与全频副本长度不一致")
        power = [sum(x*x for x in full[i:i+160])/160 for i in range(0,len(full),160)]
        for i, amplitude in enumerate(attacks):
            # Include the preceding 30 ms so a filter tail after an abrupt stop
            # is compared against the source that caused it, not silence.
            lo = max(0, i-3)
            if amplitude and sum(x*x for x in level[lo:i+6]) < .12**2 * sum(power[lo:i+6]):
                attacks[i] = 0
    peak = max(attacks)
    floor = max(45, peak*.14, statistics.median(attacks)*5)
    peaks = []
    for i in sorted(range(len(attacks)), key=attacks.__getitem__, reverse=True):
        if attacks[i] < floor:
            break
        if all(abs(j-i) >= 12 for j in peaks):
            peaks.append(i)
    return [dict(ms=i*10, strength=round(attacks[i]/peak, 4))
            for i in sorted(peaks)]


def grid(hits, bpm, duration, phase):
    """Estimate a phase from actual transients. Do not add cuts inside rests."""
    step = 60000/bpm
    if phase is None:
        if not hits:
            raise ValueError("无法估计首拍，请指定 --phase 或 --cuts")
        def distance(a, b):
            return abs((a-b+step/2) % step - step/2)
        phases = range(0, round(step), 10)
        phase = max(phases, key=lambda p: sum(h["strength"]*(1-distance(h["ms"],p)/70)
                     for h in hits if distance(h["ms"],p) < 70))
    out = []
    beat = phase
    while beat < duration:
        if not hits:  # Explicit BPM + phase, including through rests.
            out.append(round(beat))
        else:
            near = [h for h in hits if abs(h["ms"]-beat) <= min(80, step*.22)]
            if near:
                out.append(min(near, key=lambda h: abs(h["ms"]-beat))["ms"])
        beat += step
    return out


def timing(args, track, rows, wav, *, allow_single=False):
    """Explicit cuts win. Only lyric mode uses subtitle boundaries for cuts."""
    fps = args.fps
    duration = track["duration_ms"]
    detail = {}
    if args.cuts is not None:
        cuts = [int(s) for s in args.cuts.split(",")]
        detail["basis"] = "manual"
    else:
        if args.mode == "lyrics":
            ticks = sorted({a for a,_,_ in rows})
            detail["basis"] = "lyrics"
        elif args.bpm is not None:
            ticks = grid([], args.bpm, duration, args.phase or 0)
            detail.update(basis="bpm", bpm=args.bpm)
        else:
            drums = args.mode == "drums"
            hits = bass_hits(wav) if drums else track["onsets"]
            bpm = track["tempo_hint_bpm"]
            ticks = [h["ms"] for h in hits]
            detail["basis"] = "bass_attacks" if drums else "onsets"
            if bpm and not drums:
                aligned = grid(hits, bpm, duration, None)
                if len(aligned) >= max(3, len(ticks)*.4):
                    ticks = aligned
                    detail.update(basis="beat_onsets", bpm=bpm)
        detail["ticks_ms"] = ticks
        # A tick close to the clip origin counts as beat one.
        if ticks and ticks[0] < 100:
            ticks = ticks[1:]
        cuts = []
        for ms in ticks[args.every-1::args.every]:
            if ms-(cuts[-1] if cuts else 0) >= args.min_shot and duration-ms >= args.min_shot:
                cuts.append(ms)
        if not cuts and not allow_single:
            raise ValueError("没有足够的切点，请调整模式、间隔或指定 --cuts，未自动改用其他模式")
    points = [0, *cuts, duration]
    frames = [round(ms*fps/1000) for ms in points]
    if any(a >= b for a,b in zip(frames, frames[1:])):
        raise ValueError("切点须在片内严格递增，取整后每镜至少一帧")
    detail["requested_cuts_ms"] = cuts
    return frames, detail
