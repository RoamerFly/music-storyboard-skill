"""Build an offline, source-relative overview without changing the clip or its subtitles."""
import argparse
import array
import json
import math
from pathlib import Path
import subprocess
import sys

import direct
import line_review
import score
import subtitles


def envelope(audio, chroma=None):
    """100 ms RMS, streaming one mono block at a time."""
    cmd = ["ffmpeg","-nostdin","-v","error","-i",str(audio.resolve()),"-vn","-map","0:a:0",
           "-ar","8000","-ac","1","-f","s16le","pipe:1"]
    levels, samples = [], 0
    if chroma is not None:
        try:
            import numpy as np
        except ImportError as exc:
            raise ValueError("--chroma 需要本地 NumPy，也可以去掉该选项") from exc
        scale = np.rint(12*np.log2(np.arange(8,160)*10/440)).astype(int)%12
        window = np.hanning(800)
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as child:
        while raw := child.stdout.read(1600):
            pcm = array.array("h",raw)
            if sys.byteorder != "little":
                pcm.byteswap()
            samples += len(pcm)
            levels.append(math.sqrt(sum(x*x for x in pcm)/len(pcm)))
            if chroma is not None and len(pcm)==800:
                magnitudes = abs(np.fft.rfft(np.asarray(pcm)*window))[8:160]
                bins = np.bincount(scale,weights=np.sqrt(magnitudes),minlength=12)
                chroma.append(bins/(np.linalg.norm(bins)+1e-6))
        if child.wait():
            raise ValueError("整曲解码失败")
    if not levels:
        raise ValueError("音轨为空")
    return levels,round(samples/8)


def melodic_candidates(chroma,start,length):
    """Compare pitch-class motion across windows, without assuming repeated words."""
    import numpy as np
    n = length//100
    if n<40 or len(chroma)<2*n:
        return []
    values = np.asarray(chroma)
    values = values-values.mean(axis=0)
    i = round(start/100)
    ref = values[i:i+n]
    if len(ref)!=n or np.mean(np.var(ref,axis=0))<1e-5:
        return []
    num = sum(np.correlate(x,y,"valid") for x,y in zip(values.T,ref.T))
    sums = np.r_[0,np.cumsum((values**2).sum(axis=1))]
    denom = np.sqrt(np.maximum(0,sums[n:]-sums[:-n]))*np.linalg.norm(ref)
    similarity = num/np.maximum(denom,1e-8)
    hits = []
    for j in np.argsort(-similarity):
        t = int(j)*100
        if similarity[j]<.45 or len(hits)==3:
            break
        if t+length>len(chroma)*100 or abs(t-start)<length:
            continue
        if all(abs(t-r["source_ms"])>=length for r in hits):
            hits.append(dict(source_ms=t,similarity=round(float(similarity[j]),3)))
    return hits


def similar(levels, start, length):
    """Rank disjoint envelope matches. These are listening leads, not lyric matches."""
    origin = round(start/100)
    n = min(length//100, len(levels)-origin)
    if n<40 or len(levels)<2*n:
        return []
    ref = levels[origin:origin+n]
    mean = sum(ref)/n
    centered = [x-mean for x in ref]
    energy = sum(x*x for x in centered)
    if energy/n < max(1, .03*mean)**2:
        return []
    sums, squares = [0.], [0.]
    for x in levels:
        sums.append(sums[-1]+x)
        squares.append(squares[-1]+x*x)
    candidates = []
    for i in range(len(levels)-n+1):
        if i*100 < start+length and i*100+length > start:
            continue
        total = sums[i+n]-sums[i]
        var = squares[i+n]-squares[i]-total**2/n
        if var/n < max(1,.03*total/n)**2:
            continue
        r = sum(v*levels[i+j] for j,v in enumerate(centered))/math.sqrt(energy*var)
        if r>=.55:
            candidates.append((min(r,1.),i*100))
    result=[]
    for r,t in sorted(candidates,reverse=True):
        if all(abs(t-hit["source_ms"])>=length for hit in result):
            result.append(dict(source_ms=t,correlation=round(r,3)))
        if len(result)==3:
            break
    return result


def overview(levels,duration,start,length):
    if start<0 or length<=0 or start+length>duration+1:
        raise ValueError("选段超出音轨")
    peak = max(levels) or 1
    def section(a,b):
        if a>=b:
            return None
        values = levels[a//100:(b+99)//100]
        return dict(start_ms=a,end_ms=b,
                    relative_rms=round(math.sqrt(sum(x*x for x in values)/len(values))/peak,4))
    windows=[]
    for i in range(0,len(levels),100):
        if i*100<duration:
            windows.append(section(i*100,min(duration,(i+100)*100)))
    end = min(start+length,duration)
    return dict(duration_ms=duration,clip_start_ms=start,clip_end_ms=start+length,
                around_clip=dict(before=section(max(0,start-length),start),
                                 selected=section(start,end),after=section(end,min(end+length,duration))),
                windows=windows,similar_envelopes=[h for h in similar(levels,start,length)
                                                   if h["source_ms"]+length<=duration])


def neighbors(lines, start, length, rows):
    """Keep two adjacent timestamp groups on either side. No changes to the reviewed clip."""
    target = [subtitles.normalized(t) for _,_,t in rows]
    groups = {}
    for row in lines:
        if row["text"].strip():
            groups.setdefault(row["ms"],[]).append(row["text"])
    times=sorted(groups)
    def extract(stamps):
        return [dict(source_ms=t,clip_ms=t-start,texts=groups[t]) for t in stamps]
    selected = [t for t in times if start<=t<start+length]
    matches = []
    if len(target)>=2 and all(target) and len("".join(target))>=6:
        for i,t in enumerate(times):
            span=times[i:i+len(target)]
            if len(span)==len(target) and all(word in {subtitles.normalized(x) for x in groups[at]}
                                               for word,at in zip(target,span)):
                matches.append(t)
    regrouped = [x for x in line_review.occurrences(groups,target) if x["start_ms"] not in matches]
    return dict(before=extract([t for t in times if t<start][-2:]),
                after=extract([t for t in times if t>=start+length][:2]),
                in_clip_groups=len(selected),matching_line_starts_ms=matches,regrouped_matches=regrouped)


def analyze(audio,work,lrc=None,rhythm_only=False,chroma=False):
    if rhythm_only and lrc:
        raise ValueError("纯节奏模式不使用歌词")
    track = direct.read(work/"score.json")
    if audio.name!=track["source"] or not track.get("source_sha256") or score.source_digest(audio)!=track["source_sha256"]:
        raise ValueError("原始录音与分析摘要不匹配，请用 score.py 重新分析")
    start,length = track["source_start_ms"],track["duration_ms"]
    features = [] if chroma else None
    levels,duration=envelope(audio,features)
    report=overview(levels,duration,start,length)
    report["source_sha256"]=track["source_sha256"]
    if chroma:
        report["similar_chroma"]=melodic_candidates(features,start,length)
    report["lyrics"]=None
    if rhythm_only:
        return report
    review=subtitles.read_review(work,track)
    rows=subtitles.cues(track,review)
    if review.get("status")!="instrumental":
        lines,_=score.lyrics(lrc,0,duration)
        context=neighbors(lines,start,length,rows)
        adjacent = bool(context["before"] or context["after"])
        report["lyrics"]=dict(clip_status=review.get("status","unverified"),clip_lines=len(rows),
                              context_status="unverified" if adjacent else "unavailable",**context)
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio",type=Path)
    parser.add_argument("work",type=Path)
    parser.add_argument("--lrc",type=Path,help="optional full recording LRC, source-relative")
    parser.add_argument("--rhythm-only",action="store_true")
    parser.add_argument("--chroma",action="store_true",help="add local pitch-class comparison using NumPy")
    parser.add_argument("--out",type=Path,help="new JSON in the private workspace")
    args=parser.parse_args()
    try:
        report=analyze(args.audio,args.work,args.lrc,args.rhythm_only,args.chroma)
        text=json.dumps(report,ensure_ascii=False,indent=2)
        if args.out:
            with args.out.open("x",encoding="utf8") as out:
                out.write(text+"\n")
        else:
            print(text)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        raise SystemExit(f"整曲分析失败 / {exc}")
