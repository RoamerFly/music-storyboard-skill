"""Optional MV title and line animations, composited only after editing."""
import subprocess

from mix_video import probe


def stamp(ms):
    sec,cs = divmod(round(ms/10),100)
    return f"{sec//3600}:{sec//60%60:02}:{sec%60:02}.{cs:02}"


def plain(text):
    # Treat lyrics and user titles as plain text, never as ASS commands.
    return " ".join(text.split()).translate(str.maketrans({"{":"｛","}":"｝","\\":"＼"}))


def header(w,h):
    unit = max(10,round(min(w,h)*.054))
    return ["[Script Info]","ScriptType: v4.00+",f"PlayResX: {w}",f"PlayResY: {h}",
             "ScaledBorderAndShadow: yes","","[V4+ Styles]",
             "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,"
             "Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,"
             "Alignment,MarginL,MarginR,MarginV,Encoding",
             f"Style: MV,Arial,{unit},&H00FFFFFF,&H00FFFFFF,&H70000000,&H88000000,"
             f"0,0,0,0,100,100,0,0,1,{max(1,unit//24)},1,5,8,8,0,1",
             "","[Events]","Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]


def overlay(tmp, target, size, duration, title, artist, rows, fps, extra=()):
    w,h = size
    unit = max(10,round(min(w,h)*.054))
    lines = header(w,h)
    def add(a,b,effects,text):
        if stamp(a)==stamp(b):
            raise ValueError("字幕持续时间不足 10 ms")
        lines.append(f"Dialogue: 0,{stamp(a)},{stamp(b)},MV,,0,0,0,,{{{effects}}}{plain(text)}")
    x = w//2
    for text,y,scale in ((title,.22,1.48),(artist,.30,.76)):
        if text:
            fade = min(320,duration//4)
            add(0,min(duration,2600),rf"\pos({x},{round(h*y)})\fs{round(unit*scale)}\fad({fade},{fade})",text)
    for a,b,text in rows:
        fade = min(140,(b-a)//4)
        y = round(h*.84)
        add(a,b,rf"\move({x},{y+unit//3},{x},{y},0,{max(1,fade)})\fad({fade},{fade})",text)
    lines.extend(extra)
    (tmp/"overlay.ass").write_text("\n".join(lines)+"\n",encoding="utf-8-sig")
    src = tmp/"clean.mp4"
    target.rename(src)
    subprocess.run(["ffmpeg","-v","error","-nostdin","-n","-i","clean.mp4","-vf","ass=overlay.ass",
                    "-c:v","libx264","-crf","18","-preset","veryfast","-c:a","copy",
                    "-movflags","+faststart",str(target.resolve())],cwd=tmp,check=True)
    video,audio = probe(target)["streams"]
    if int(video["nb_frames"])!=round(duration*fps/1000) or abs(float(audio["duration"])*1000-duration)>25:
        raise ValueError("叠字后音画长度异常")
