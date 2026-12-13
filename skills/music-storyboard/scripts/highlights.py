"""Find high-energy windows, then cut a verified musical phrase at source quality."""
import argparse
import array
import itertools
import json
import math
from pathlib import Path
import subprocess
import wave


def shortlist(audio, length=15000, count=4):
    """Screen at 100 ms resolution. This ranks power, not lyric or chorus identity."""
    if length < 500 or length % 100 or count < 1:
        raise ValueError("扫描长度须为 100 毫秒的整数倍且至少 500 毫秒")
    windows = length // 100
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(audio.resolve()), "-vn",
           "-ar", "16000", "-ac", "1", "-f", "s16le", "pipe:1"]
    values = []
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        while len(chunk := proc.stdout.read(3200)) == 3200:
            samples = array.array("h", chunk)
            values.append(sum(v*v for v in samples) / (1600*32768**2))
        if proc.wait():
            raise ValueError("音轨解码失败")
    acc = list(itertools.accumulate(values, initial=0))
    ordered = sorted(((acc[i+windows]-acc[i],i) for i in range(len(acc)-windows)),
                     key=lambda x: -x[0])
    picks = []
    for energy,i in ordered:
        start = i*100
        if energy <= 0 or any(abs(p["start_ms"]-start)<length for p in picks):
            continue
        picks.append(dict(start_ms=start, end_ms=start+length,
                          mono_rms_dbfs=round(10*math.log10(energy/windows),2)))
        if len(picks) == count:
            break
    return picks


def cut(audio, out, start, length=15000, fade_in=0, fade_out=0, *, make_mp3=True):
    if min(start,fade_in,fade_out)<0 or length<500 or fade_in+fade_out>length:
        raise ValueError("检查时间范围和淡入淡出长度")
    out.mkdir(exist_ok=True, parents=True)
    wav, mp3 = out/"bgm.wav", out/"bgm.mp3"
    if wav.exists() or mp3.exists():
        raise FileExistsError("请使用新目录，避免覆盖已有 BGM")
    filters = [f"atrim=start={start/1000}:end={(start+length)/1000}", "asetpts=PTS-STARTPTS"]
    if fade_in:
        filters.append(f"afade=t=in:d={fade_in/1000}")
    if fade_out:
        filters.append(f"afade=t=out:st={(length-fade_out)/1000}:d={fade_out/1000}")
    ff = ["ffmpeg","-v","error","-n","-nostdin"]
    subprocess.run(ff+["-i",str(audio.resolve()),"-vn","-af",",".join(filters),
                       "-map_metadata","-1","-acodec","pcm_s16le",str(wav)],check=True)
    with wave.open(str(wav),"rb") as src:
        if abs(src.getnframes()-round(src.getframerate()*length/1000))>1:
            wav.unlink()
            raise ValueError("所选区间不足指定时长，请提前起点")
    if make_mp3:
        subprocess.run(ff+["-i",str(wav),"-c:a","libmp3lame","-b:a","320k",
                           "-map_metadata","-1",str(mp3)],check=True)
    return wav


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio",type=Path)
    parser.add_argument("--out",type=Path)
    parser.add_argument("--start",type=int,help="cut from this ms, otherwise list candidates")
    parser.add_argument("--length",type=int,default=15000)
    parser.add_argument("--fade-in",type=int,default=0)
    parser.add_argument("--fade-out",type=int,default=0)
    args=parser.parse_args()
    if args.start is None:
        print(json.dumps(shortlist(args.audio,args.length),indent=2))
    elif args.out is None:
        parser.error("导出音频需要 --out")
    else:
        print(cut(**vars(args)))
