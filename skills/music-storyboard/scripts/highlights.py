"""Find high-energy windows, then cut a verified musical phrase at source quality."""
import argparse
import array
import itertools
import json
import math
from pathlib import Path
import subprocess
import wave


def phrase_intervals(data):
    """Require explicit vocal spans, never treat adjacent LRC starts as ends."""
    if not isinstance(data, dict) or not isinstance(data.get("phrases"), list):
        raise ValueError("请提供包含 phrases 数组的原曲标注")
    left, right, margin = (data.get(k) for k in
                           ("coverage_start_ms", "coverage_end_ms", "uncertainty_ms"))
    if not all(type(x) is int for x in (left, right, margin)) or not (0 <= left < right and margin >= 0):
        raise ValueError("请标明已检查的原曲范围和非负时间误差（整数毫秒）")
    spans = []
    for row in data["phrases"]:
        if not isinstance(row, dict):
            raise ValueError("每句应为含 ms、end_ms 的对象")
        a, b = row.get("ms"), row.get("end_ms")
        if type(a) is not int or type(b) is not int or not left <= a < b <= right:
            raise ValueError("每句须有已核对的原曲起止时间，不能仅提供句首")
        spans.append((a, b))
    if not spans:
        raise ValueError("没有已核对的唱词区间，纯音乐请使用普通能量筛选")
    return left, right, margin, spans


def phrase_candidate(acc, start, windows, timing):
    """Suggest, but never silently apply, a replacement for a power peak.

    acc is cumulative energy in 100 ms bins. All annotations use source ms.
    A candidate must include at least one phrase and protect both endpoints.
    """
    left, right, margin, spans = timing
    peak = acc[start + windows] - acc[start]
    choices = []
    for i in range(max(0, start-20), min(len(acc)-windows, start+21)):
        a, b = i*100, (i+windows)*100
        power = acc[i+windows] - acc[i]
        if peak <= 0 or power < 0.85*peak or a-margin < left or b+margin > right:
            continue
        if any(x-margin < edge < y+margin for edge in (a, b) for x, y in spans):
            continue
        if not any(a <= x and y <= b for x, y in spans):
            continue
        choices.append((power, -abs(i-start), i))
    if not choices:
        return {"status":"review", "reason":"未找到两端均避开标注人声且满足能量和覆盖范围的窗口"}
    power, _, i = max(choices)
    return {"status":"candidate", "start_ms":i*100, "end_ms":(i+windows)*100,
            "change_ms":(i-start)*100, "power_change_db":round(10*math.log10(power/peak),2),
            "uncertainty_ms":margin}


def shortlist(audio, length=15000, count=4, phrases=None):
    """Rank energy windows, optionally adding an independently checked alternative."""
    if length < 500 or length % 100 or count < 1:
        raise ValueError("扫描长度须为 100 毫秒的整数倍且至少 500 毫秒")
    windows = length // 100
    timing = phrase_intervals(phrases) if phrases is not None else None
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
        if timing is not None:
            picks[-1]["phrase_check"] = phrase_candidate(acc, i, windows, timing)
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
    parser.add_argument("--phrases",type=Path,help="checked vocal intervals JSON for scanning only")
    parser.add_argument("--fade-in",type=int,default=0)
    parser.add_argument("--fade-out",type=int,default=0)
    args=parser.parse_args()
    if args.start is None:
        try:
            data = json.loads(args.phrases.read_text(encoding="utf-8-sig")) if args.phrases else None
            if args.phrases and data is None:
                raise ValueError("缺少原曲标注")
            print(json.dumps(shortlist(args.audio,args.length,phrases=data),indent=2,ensure_ascii=False))
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    elif args.phrases:
        parser.error("--phrases 只用于扫描，不移动用户指定的起点")
    elif args.out is None:
        parser.error("导出音频需要 --out")
    else:
        print(cut(args.audio,args.out,args.start,args.length,args.fade_in,args.fade_out))
