"""Experimental cartoon mouth activity vs isolated voice. Never retime from this proxy."""
import argparse
import json
import math
from pathlib import Path

import mix_video
import performance
from score import source_digest
import stems
import visual_cues


def opening(pixels):
    """Relative height of a darker interior component on a light cartoon face."""
    green = pixels[1::3]
    skin = sorted(green)[1200]
    # Allow dim palettes only when the region still contains real contrast.
    if skin<48 or (skin<80 and skin-min(green)<16):
        return None
    dark = {i for i,x in enumerate(green) if x<skin*.83}
    if len(dark)>720:
        return None
    best = (0,0.)
    clipped = False
    while dark:
        queue = [dark.pop()]
        x0,y0,x1,y1 = 40,40,0,0
        for i in queue:
            x,y = i%40,i//40
            x0,y0,x1,y1 = min(x0,x),min(y0,y),max(x1,x),max(y1,y)
            for j in (i-40,i+40,i-1,i+1):
                if j in dark and abs(j%40-x)<=1:
                    dark.remove(j)
                    queue.append(j)
        if min(x0,y0)==0 or max(x1,y1)==39:
            if 5<=x1-x0<=25 and 12<=x0+x1<=66 and y1-y0>=4:
                clipped = True
            continue
        if not 9<=x0+x1<=69 or not 13<=y0+y1<=67:
            continue
        w,h = x1-x0+1,y1-y0+1
        if w<3 or h>w*2 or h>24:
            continue
        best = max(best,(len(queue),min(1.,(h-1)/max(7,w*.65))))
    return None if clipped and not best[0] else round(best[1],3)


def activity(voice,fps,count):
    env = performance.envelope(voice)
    if abs(len(env)/100-count/fps)>.01+1/fps:
        raise ValueError("人声与画面时长不符")
    # Undo the log used by the alignment envelope, then normalize to a robust peak.
    linear = [math.expm1(x) for x in env]
    peak = sorted(linear)[int(.95*len(linear))] if linear else 0
    if peak<.1:
        raise ValueError("人声过弱")
    return [round(min(1, max(linear[int(i*100/fps):math.ceil((i+1)*100/fps)],default=0)/peak),4)
            for i in range(count)]


def lag_hint(mouth,voice,fps):
    valid = [x for x in mouth if x is not None]
    if (len(valid)<fps*2 or len(valid)<len(mouth)*.85 or max(valid)-min(valid)<.22
            or max(voice)-min(voice)<.2):
        return dict(status="insufficient")
    ratings = []
    for shift in range(-round(.5*fps),round(.5*fps)+1):
        pairs = [(voice[i],mouth[i+shift]) for i in range(len(voice))
                 if 0<=i+shift<len(mouth) and mouth[i+shift] is not None]
        if len(pairs)<fps*1.5:
            continue
        a,b = zip(*pairs)
        ratings.append((performance.correlation(a,b),shift))
    if not ratings:
        return dict(status="insufficient")
    top,shift = max(ratings)
    other = max((v for v,k in ratings if abs(k-shift)>max(1,.1*fps)),default=top)
    result = dict(correlation=round(top,3),margin=round(top-other,3),status="uncertain")
    if top>=.55 and top-other>=.10 and abs(shift)<round(.5*fps):
        result.update(status="candidate",lag_frames=shift,lag_ms=round(shift*1000/fps))
    return result


def diagnose(mouth,voice,fps,start):
    if not mouth or len(mouth)!=len(voice):
        raise ValueError("人声与嘴部采样帧数不符")
    hint = lag_hint(mouth,voice,fps)
    valid = [x for x in mouth if x is not None]
    flags = []
    for i,x in enumerate(mouth):
        if x is None:
            issue = "区域不可判读"
        elif x<=.18 and voice[i]>=.25:
            issue = "有声时嘴部开合较小"
        elif x>=.55 and voice[i]<=.045:
            issue = "弱声时嘴部仍张开"
        else:
            continue
        if flags and flags[-1]["issue"]==issue and flags[-1]["end_frame"]==start+i:
            flags[-1]["end_frame"] += 1
        else:
            flags.append(dict(issue=issue,start_frame=start+i,end_frame=start+i+1))
    flags = [f for f in flags if f["end_frame"]-f["start_frame"]>=max(2,math.ceil(fps*.12))]
    if not valid or max(valid)-min(valid)<.22 or len(valid)<len(mouth)*.75:
        flags = [dict(issue="区域变化不足或遮挡，请重选",start_frame=start,end_frame=start+len(mouth))]
    for issue in flags:
        issue.update(start_ms=round(issue["start_frame"]*1000/fps),end_ms=round(issue["end_frame"]*1000/fps))
    return dict(start_frame=start,end_frame=start+len(mouth),valid_frames=len(valid),lag=hint,
                flags=flags,opening=mouth,voice=voice)


def check(video,voice,fps,ranges):
    src = mix_video.video_info(video,1)
    size = (src["width"],src["height"])
    count = round(src["duration_ms"]*fps/1000)
    levels = activity(voice,fps,count)
    reports = []
    for r in ranges:
        a,b,roi = r["start_frame"],r["end_frame"],r["roi"]
        if not 0<=a<b<=count:
            raise ValueError("演唱检查区间越界")
        frames = visual_cues.samples(video,src["stream"],size,fps,"contain",roi,a,b)
        curve = [opening(p) for p in frames]
        report = diagnose(curve,levels[a:b],fps,a)
        report.update(roi=roi)
        reports.append(report)
    return dict(version=1,fps=fps,video_sha256=source_digest(video),voice_sha256=source_digest(voice),
                method="cartoon_contrast_vs_vocal_activity",ranges=reports,
                flags=[flag for r in reports for flag in r["flags"]])


def save(dest,data):
    dest.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path)
    p.add_argument("audio",type=Path,help="matching master WAV")
    p.add_argument("--stems-dir",required=True,type=Path)
    p.add_argument("--roi",required=True,type=float,nargs=4)
    p.add_argument("--fps",type=int,default=24)
    p.add_argument("--out",type=Path,required=True)
    args = p.parse_args()
    if args.out.exists() or not 1<=args.fps<=120:
        p.error("检查新报告路径与帧率")
    voice = stems.verified(args.stems_dir,"人声.wav",args.audio)
    count = round(mix_video.video_info(args.video,1)["duration_ms"]*args.fps/1000)
    result = check(args.video,voice,args.fps,[dict(start_frame=0,end_frame=count,roi=args.roi)])
    args.out.parent.mkdir(exist_ok=True,parents=True)
    save(args.out,result)
    print(args.out.resolve())
