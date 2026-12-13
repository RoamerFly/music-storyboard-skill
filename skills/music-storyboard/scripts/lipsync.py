"""Local post-process for one continuous singer close-up. No uploads or downloads."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import wave

from mix_video import ff, probe, publish, video_info


def pcm(source, target, channels, rate):
    ff("-i",source.resolve(),"-map","0:a:0","-vn","-map_metadata","-1",
       "-ar",rate,"-ac",channels,"-c:a","pcm_s16le",target)
    with wave.open(str(target),"rb") as src:
        return src.getnframes()/src.getframerate()


def infer(engine, model, backend, face, voice, folder):
    subprocess.run([str(engine.resolve()),"--task","gen","--family","latentsync",
        "--model",str(model.resolve()),"--backend",backend,"--audio",str(voice),
        "--request-option",f"reference_video_file={face.resolve()}",
        "--request-option","fps=25","--out-dir",str(folder)],check=True)


def sync(video, music, out, *, engine, model, vocals=None, backend="cpu"):
    if not out.name or out.name=="..":
        raise ValueError("请指定新输出目录")
    for p in [video,music,engine,model,vocals]:
        if p is not None and not p.is_file():
            raise ValueError(f"本地文件不存在 / {p.name}")
    info = video_info(video,1)
    out.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix=".lip-",dir=out.parent.resolve()) as td:
        tmp = Path(td)
        full,voice = tmp/"full.wav",tmp/"voice.wav"
        seconds = pcm(music,full,2,48000)
        driving = pcm(vocals or music,voice,1,16000)
        if seconds < .5 or abs(seconds-driving)>.01:
            raise ValueError("镜头音频过短或人声与原混音时长不一致")
        if abs(info["duration_ms"]-seconds*1000)>40:
            raise ValueError("请提供与单镜音频等长的视频，避免来回重复画面")
        raw = tmp/"frames"
        raw.mkdir()
        infer(engine,model,backend,video,voice,raw)
        spec = json.loads((raw/"latentsync_video.json").read_text(encoding="utf-8-sig"))
        width,height,n,fps = (spec[k] for k in ("width","height","frames","fps"))
        pixels = raw/"latentsync_video_rgb24.rgb"
        if (spec.get("format")!="rgb24" or fps!=25 or
                not all(type(k) is int and k>0 for k in (width,height,n))
                or pixels.stat().st_size!=3*n*width*height or n<round(seconds*fps)):
            raise ValueError("对口型后端输出与目标帧数、尺寸或格式不符")
        ready = tmp/"ready"
        ready.mkdir()
        target = ready/"演唱.mp4"
        ff("-f","rawvideo","-pixel_format","rgb24","-video_size",f"{width}x{height}",
           "-framerate",fps,"-i",pixels,"-i",full,"-map","0:v","-map","1:a",
           "-vf",f"trim=end_frame={round(seconds*fps)},pad=ceil(iw/2)*2:ceil(ih/2)*2",
           "-c:v","libx264","-crf",18,"-pix_fmt","yuv420p","-c:a","aac","-b:a","192k",
           "-movflags","+faststart",target)
        v,a = probe(target)["streams"]
        if int(v["nb_frames"])!=round(seconds*fps) or abs(float(a["duration"])-seconds)>.025:
            raise ValueError("封装后视频帧数或主音轨时长异常")
        return publish(ready,out)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path,help="one stable single-face shot")
    p.add_argument("music",type=Path,help="corresponding shot WAV, kept in the output")
    p.add_argument("--vocals",type=Path,help="optional aligned, isolated vocal stem")
    p.add_argument("--engine",type=Path,required=True,help="local audiocpp_cli executable")
    p.add_argument("--model",type=Path,required=True,help="local LatentSync GGUF")
    p.add_argument("--backend",choices=("cpu","cuda","vulkan","metal","hip"),default="cpu")
    p.add_argument("--out",type=Path,required=True)
    try:
        print(sync(**vars(p.parse_args())).resolve())
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"口型处理未完成 / {exc}")
