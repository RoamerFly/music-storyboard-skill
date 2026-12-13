"""Find change candidates and produce frame-numbered evidence for host review."""
import argparse
import json
import math
from pathlib import Path
import statistics
import subprocess
import tempfile

import mix_video
from score import source_digest


def signal(path,stream,fps):
    filters = f"setpts=PTS-STARTPTS,fps={fps}:round=up,scale=48:48:flags=area,format=gray"
    cmd = ["ffmpeg","-nostdin","-v","error","-i",str(path),"-map",f"0:{stream}","-an",
           "-vf",filters,"-fps_mode","passthrough","-f","rawvideo","pipe:1"]
    values = []
    prev = None
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        while len(frame := proc.stdout.read(2304))==2304:
            if prev is None:
                values.append((0.,0.))
            else:
                # Include small gestures that disappear in a whole-frame average.
                delta = [abs(a-b) for a,b in zip(frame,prev)]
                blocks = [sum(delta[y*48+x:y*48+x+8]) for y in range(48) for x in range(0,48,8)]
                peak = max(sum(blocks[k+j:k+48:6]) for k in range(0,288,48) for j in range(6))
                values.append((sum(delta)/2304,peak/64))
            prev = frame
        if proc.wait() or not values or frame:
            raise ValueError(f"读帧失败 / {path.name}")
    return values


def select(values,fps,windows):
    scores = [avg+.25*local for avg,local in values]
    median = statistics.median(scores)
    mad = statistics.median(abs(s-median) for s in scores)
    limit = max(3,median+2.5*mad)
    chosen = {n:{"coverage"} for n in range(0,len(values),fps)}
    chosen.setdefault(len(values)-1,set()).add("end")
    suppressed = set()
    gap = max(1,round(fps*.35))
    for n in sorted(range(1,len(values)),key=lambda i:-scores[i]):
        if scores[n]<limit:
            break
        if n in suppressed:
            continue
        chosen.setdefault(n,set()).add("change")
        suppressed.update(range(n-gap+1,n+gap))
        chosen.setdefault(max(0,n-max(1,round(.125*fps))),set()).add("before")
    for start,end in windows:
        a,b = (math.ceil(t*fps/1000) for t in (start,end))
        if not 0<=a<b<=len(values):
            raise ValueError(f"精查窗口 {start}–{end} ms 越界或不含采样帧")
        for n in range(a,b):
            chosen.setdefault(n,set()).add("detail")
    return [dict(frame=n,ms=round(n*1000/fps,3),reason=sorted(chosen[n]),
                 change=round(values[n][0],3),local_change=round(values[n][1],3))
            for n in sorted(chosen)]


def sheets(path,info,rows,fps,folder):
    # Label before selecting to preserve frame numbers. Store filters in a file
    # so Windows command-line limits do not truncate longer lists.
    width,height = (180,272) if info["width"]<=info["height"] else (272,180)
    font = Path("C:/Windows/Fonts/consola.ttf")
    fontarg = r"fontfile='C\:/Windows/Fonts/consola.ttf':" if font.exists() else ""
    picks = "+".join(f"eq(n,{r['frame']})" for r in rows)
    graph = (f"setpts=PTS-STARTPTS,fps={fps}:round=up,"
             f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
             f"pad={width}:{height+26}:(ow-iw)/2:({height}-ih)/2,setsar=1,"
             f"drawtext={fontarg}text='F%{{n}}  %{{pts\\:flt}}s':fontsize=15:"
             f"fontcolor=white:x=6:y={height+4},select='{picks}',tile=5x4:padding=2")
    script = folder/"frames.txt"
    script.write_text(graph,encoding="utf8")
    prefix = f"{info['id']:03}-"
    mix_video.ff("-i",path,"-map",f"0:{info['stream']}","-an","-filter_script:v",script,
                 "-fps_mode","passthrough","-q:v",2,"-start_number",1,folder/(prefix+"%03d.jpg"))
    script.unlink()
    for i,row in enumerate(rows):
        sheet = f"{prefix}{i//20+1:03}.jpg"
        if not (folder/sheet).is_file():
            raise ValueError("证据图页数不足")
        row.update(sheet=sheet,cell=i%20+1)


def build(paths,out,fps=24,detail=()):
    if not 1<=fps<=120 or not paths or len(set(p.resolve() for p in paths))!=len(paths):
        raise ValueError("检查帧率或重复素材")
    windows = {i:[] for i in range(1,len(paths)+1)}
    for spec in detail:
        idx,start,end = map(int,spec.split(":"))
        if idx not in windows:
            raise ValueError("精查窗口素材编号无效")
        windows[idx].append((start,end))
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        ready = Path(temp)/"index"
        ready.mkdir()
        catalog = dict(version=1,fps=fps,sources=[])
        for i,path in enumerate(paths,1):
            info = mix_video.video_info(path,i)
            values = signal(path,info["stream"],fps)
            rows = select(values,fps,windows[i])
            sheets(path,info,rows,fps,ready)
            info.update(sha256=source_digest(path),frame_count=len(values),frames=rows)
            catalog["sources"].append(info)
        (ready/"index.json").write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding="utf8")
        return mix_video.publish(ready,out)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("videos",nargs="+",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--fps",type=int,default=24)
    p.add_argument("--detail",action="append",default=[],metavar="ID:START_MS:END_MS")
    args = p.parse_args()
    try:
        print(build(args.videos,args.out,args.fps,args.detail).resolve())
    except (OSError,ValueError,subprocess.CalledProcessError) as exc:
        raise SystemExit(f"回片索引未生成 / {exc}")
