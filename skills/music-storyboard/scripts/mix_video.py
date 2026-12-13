"""Local footage profiling, contact sheets and frame-counted hard cuts."""
import itertools
import json
import subprocess


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", *map(str,args)], check=True)


def probe(path):
    return json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=index,codec_type,duration,nb_frames,width,height,avg_frame_rate,start_time:stream_disposition=attached_pic",
        "-of", "json", str(path.resolve())]))


def video_info(path, idx):
    data = probe(path)
    stream = next((s for s in data["streams"] if s["codec_type"] == "video"
                   and not s.get("disposition",{}).get("attached_pic")), None)
    if not stream:
        raise ValueError(f"缺少视频轨 / {path.name}")
    duration = round(1000*float(stream.get("duration") or data["format"].get("duration",0)))
    if duration <= 0:
        raise ValueError(f"无法确定素材长度 / {path.name}")
    return dict(id=idx, file=path.name, duration_ms=duration, stream=stream["index"],
                width=stream["width"], height=stream["height"])


def inspect(paths, sources, folder):
    folder.mkdir(parents=True, exist_ok=False)
    for path, src in zip(paths, sources):
        # Each tile corresponds to the start of a source second, in reading order.
        ff("-i", path, "-map", f"0:{src['stream']}", "-an", "-vf",
           "setpts=PTS-STARTPTS,fps=1:round=up,scale=256:192:force_original_aspect_ratio=decrease,"
           "pad=256:192:(ow-iw)/2:(oh-ih)/2,setsar=1,tile=4x3:padding=2",
           "-q:v", 3, "-start_number", 0, folder/f"{src['id']:03}-%03d.jpg")
    (folder/"catalog.json").write_text(json.dumps(sources, ensure_ascii=False, indent=2),
                                      encoding="utf-8")


def profile(path, stream):
    """One small grayscale frame per 100 ms. Large jumps are potential source cuts."""
    cmd = ["ffmpeg","-nostdin","-v","error","-i",str(path),"-map",f"0:{stream}","-an",
           "-vf","setpts=PTS-STARTPTS,fps=10:round=up,scale=32:18,format=gray","-f","rawvideo","pipe:1"]
    motion, dark, jumps = [0.], [0], [0]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        last = None
        while len(frame := proc.stdout.read(576)) == 576:
            diff = 0 if last is None else sum(abs(x-y) for x,y in zip(frame,last))/576
            motion.append(motion[-1]+min(1,diff/20))
            dark.append(dark[-1]+(sum(frame)<576*10))
            jumps.append(jumps[-1]+(diff>55))
            last = frame
        if proc.wait() or last is None:
            raise ValueError(f"无法解码视频 / {path.name}")
    return motion, dark, jumps


def measure(profile, begin, end):
    motion, dark, jumps = profile
    a = min(len(dark)-2, int(begin//100))
    b = min(len(dark)-1, max(a+1, int(end//100)))
    k = min(a+1,b)
    return ((motion[b]-motion[k])/max(1,b-k), (dark[b]-dark[a])/(b-a), jumps[b]-jumps[k])


def framing(size, fit):
    w,h = size
    if fit == "cover":
        return f"scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,crop={w}:{h}"
    return f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"


def render(temp, dest, paths, sources, shots, wav, size, fps, fit, duration):
    box = framing(size, fit)
    seq = []
    for n, shot in enumerate(shots):
        name = f"shot{n:05}.mp4"
        idx = shot["id"]-1
        frames = shot["end_frame"]-shot["start_frame"]
        rate = shot.get("speed",1.)
        timing = "setpts=PTS-STARTPTS" if rate==1 else (
            f"trim=duration={(shot['out_ms']-shot['in_ms'])/1000:.9f},settb=AVTB,setpts=(PTS-STARTPTS)/{rate}")
        ff("-ss", f"{shot['in_ms']/1000:.6f}", "-i", paths[idx], "-map", f"0:{sources[idx]['stream']}",
           "-an", "-map_metadata", "-1", "-map_chapters", "-1", "-vf",
           f"{timing},fps={fps}:round=up,{box},setsar=1,format=yuv420p,tpad=stop_mode=clone:stop=1",
           "-frames:v", frames, "-c:v", "libx264", "-crf", 18, "-preset", "veryfast",
           "-bf", 0, "-video_track_timescale", fps*1000, temp/name)
        stream = probe(temp/name)["streams"][0]
        if int(stream.get("nb_frames",0)) != frames:
            raise ValueError(f"镜头 {n+1} 解码帧不足，请缩短素材可用范围")
        seq.append(f"file '{name}'\nduration {frames/fps:.9f}\n")
    (temp/"join.txt").write_text("".join(seq), encoding="ascii")
    ff("-f","concat","-safe",1,"-i",temp/"join.txt","-i",wav,"-map","0:v:0","-map","1:a:0",
       "-map_metadata","-1","-c:v","copy","-c:a","aac","-ar",48000,"-b:a","192k",
       "-movflags","+faststart",dest)
    streams = probe(dest)["streams"]
    video, audio = streams
    if (video["codec_type"] != "video" or audio["codec_type"] != "audio"
            or int(video["nb_frames"]) != shots[-1]["end_frame"]
            or abs(float(video["duration"])*1000-duration) > 1000/fps
            or abs(float(audio["duration"])*1000-duration) > 25):
        raise ValueError("成片帧数或音画时长异常")


def publish(ready, out):
    for num in itertools.count(1):
        dst = out if num == 1 else out.with_name(f"{out.name}-v{num:02}")
        if dst.exists() or dst.is_symlink():
            continue
        try:
            ready.rename(dst)
            return dst
        except FileExistsError:
            continue
