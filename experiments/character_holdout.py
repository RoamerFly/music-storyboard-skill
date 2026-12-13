"""Frozen synthetic fixtures for changes, mouth activity and abstention. Needs Pillow."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys

from PIL import Image,ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/music-storyboard/scripts"))
import event_index
import visual_cues
import vocal_review

# Frame labels come from the animation schedule, never from the detector.
ON = [(11,22),(38,46),(58,72),(84,93)]


def draw(variant,n):
    bg,skin,ink = [("#40588b","#ffdfac","#4f2531"),("#ea885d","#b6efed","#202345"),
                   ("#c9d0be","#524b67","#282238"),("#68406d","#fedecf","#512e45")][variant]
    im = Image.new("RGB",(240,240),bg)
    p = ImageDraw.Draw(im)
    x = 120+round(24*math.sin(n/12)) if variant==1 else 120
    y = 115
    if variant in (0,3):
        for sign in (-1,1):
            z=x+sign*51
            p.ellipse([z-23,31,z+23,85],fill=skin,outline=ink,width=5)
        p.ellipse((x-77,42,x+77,199),fill=skin,outline=ink,width=5)
    else:
        p.line((x,40,x,20),fill=ink,width=6)
        p.ellipse((x-9,9,x+9,27),fill="#ffd26a",outline=ink,width=3)
        p.rounded_rectangle([x-80,38,x+80,194],radius=24,fill=skin,outline=ink,width=6)
    for z in (x-31,x+31):
        p.ellipse([z-8,y-27,z+8,y-6],fill=ink)
        p.ellipse([z-4,y-25,z+1,y-20],fill="white")
    if any(a<=n<b for a,b in ON):
        p.ellipse([x-13,126,x+13,144],fill=ink)
    else:
        p.line([x-12,135,x+12,135],fill=ink,width=2)
    if variant==3:
        p.rounded_rectangle((60,114,180,166),8,fill="#301e38")
    return im


def run(folder):
    folder.mkdir(parents=True,exist_ok=False)
    report = []
    sheet = Image.new("RGB",(960,480))
    for v,label in enumerate(("front","moving","low_contrast","occluded")):
        path = folder/(label+".mp4")
        raw = [draw(v,i) for i in range(96)]
        for row,n in enumerate((5,16)):
            sheet.paste(raw[n],(240*v,240*row))
        subprocess.run(["ffmpeg","-v","error","-n","-f","rawvideo","-pix_fmt","rgb24","-s","240x240",
                        "-r","24","-i","pipe:0","-c:v","libx264","-pix_fmt","yuv420p",str(path)],
                       input=b"".join(f.tobytes() for f in raw),check=True)
        rows = event_index.select(event_index.signal(path,0,24),24,[])
        peaks = [r["frame"] for r in rows if "change" in r["reason"]]
        curve = [vocal_review.opening(px) for px in visual_cues.samples(
            path,0,(240,240),24,"cover",[.32,.47,.68,.66],0,96)]
        edges = [i for i in range(1,len(curve)) if None not in (curve[i-1],curve[i])
                 and curve[i-1]<.4<=curve[i]]
        expected = [] if v==3 else [a for a,b in ON]
        errors = [min([abs(hit-i) for hit in edges],default=999) for i in expected]
        report.append(dict(case=label,expected=expected,change_candidates=peaks,observed=edges,
                           candidate_hits=sum(any(abs(t-a)<=2 for t in peaks) for a in expected),
                           within_one_frame=sum(e<=1 for e in errors),rejected_frames=curve.count(None),
                           false_triggers=sum(not any(abs(t-a)<=1 for a in expected) for t in edges)))
    sheet.save(folder/"fixtures.jpg",quality=95)
    (folder/"report.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    return report


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    print(run(parser.parse_args().folder))
