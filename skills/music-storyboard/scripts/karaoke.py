"""Validate editable lyric marks and render syllable sweeps on a clip timeline."""
import argparse
import base64
import io
import json
from pathlib import Path
import subprocess
import wave

import mv_text
import stems
from score import source_digest
from subtitles import normalized


def check(data,duration,rows=()):
    if (data.get("version")!=1 or data.get("duration_ms")!=duration or
            not isinstance(data.get("lines"),list) or not data["lines"]):
        raise ValueError("逐字时间线版本、时长或句子不符")
    prev = 0
    checked = []
    for line in data["lines"]:
        a,b,text,words = (line[key] for key in ("ms","end_ms","text","words"))
        if (type(a) is not int or type(b) is not int or not prev<=a<b<=duration or
                not isinstance(text,str) or not isinstance(words,list) or not words):
            raise ValueError("逐字行越界、空白或重叠")
        chars = normalized(text)
        if len(chars)!=len(words) or any(w["char"]!=c for w,c in zip(words,chars)):
            raise ValueError("逐字记录与原文不符")
        starts = [w["ms"] for w in words]+[b]
        if (any(type(ms) is not int for ms in starts) or starts[0]<a or
            any(round(x/10)>=round(y/10) for x,y in zip(starts,starts[1:]))):
            raise ValueError("逐字时间须在行内按顺序排列，ASS 精度为 10 ms")
        checked.append((a,b,text))
        prev = b
    if rows and list(rows)!=checked:
        raise ValueError("逐字文件和当前字幕内容或时刻不一致")
    return checked


def dialogues(data,w,h):
    check(data,data["duration_ms"])
    result = []
    for line in data["lines"]:
        words = line["words"]
        pieces = [""]*len(words)
        i = -1
        for c in mv_text.plain(line["text"]):
            if normalized(c):
                i += 1
            pieces[max(i,0)] += c
        points = [round(x["ms"]/10) for x in words]+[round(line["end_ms"]/10)]
        intro = points[0]-round(line["ms"]/10)
        body = rf"{{\pos({w//2},{round(h*.84)})\1c&H66DBFF&\2c&HFFFFFF&}}"
        if intro:
            body += rf"{{\k{intro}}}\h"
        for text,start,end in zip(pieces,points,points[1:]):
            body += rf"{{\kf{end-start}}}"+text
        result.append(f"Dialogue: 0,{mv_text.stamp(line['ms'])},{mv_text.stamp(line['end_ms'])},MV,,0,0,0,,{body}")
    return result


def render(data,w=1080,h=1920):
    return "\n".join(mv_text.header(w,h)+dialogues(data,w,h))+"\n"


def listen(data,mix,folder=None):
    check(data,data["duration_ms"])
    if source_digest(mix)!=data.get("input_sha256"):
        raise ValueError("试听页与配乐不匹配")
    inputs = {"mix":mix}
    if folder:
        inputs["voice"] = stems.verified(folder,"人声.wav",mix)
    media = {}
    for key,path in inputs.items():
        raw = subprocess.check_output(["ffmpeg","-v","error","-nostdin","-i",str(path.resolve()),
                "-map","0:a:0","-vn","-ar","16000","-ac","1","-f","s16le","pipe:1"])
        if abs(len(raw)/32-data["duration_ms"])>1:
            raise ValueError("试听音频长度与逐字记录不同")
        buf = io.BytesIO()
        with wave.open(buf,"wb") as f:
            f.setparams((1,2,16000,0,"NONE",""))
            f.writeframes(raw)
        media[key] = base64.b64encode(buf.getvalue()).decode("ascii")
    source = Path(__file__).with_name("words.html").read_text(encoding="utf8")
    return source.replace("__AUDIO__",json.dumps(media)).replace(
        "__DATA__",json.dumps(data,ensure_ascii=False,allow_nan=False).replace("<",r"\u003c"))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("words",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--size",default="1080x1920")
    p.add_argument("--listen",type=Path,help="master WAV to make an offline HTML editor instead of ASS")
    p.add_argument("--stems-dir",type=Path,help="add the corresponding vocal track to the editor")
    args = p.parse_args()
    try:
        w,h = map(int,args.size.split("x"))
        if min(w,h)<16:
            raise ValueError("请检查宽高")
        data = json.loads(args.words.read_text(encoding="utf-8-sig"))
        if args.stems_dir and not args.listen:
            raise ValueError("--stems-dir 只用于 --listen")
        script = listen(data,args.listen,args.stems_dir) if args.listen else render(data,w,h)
        with args.out.open("x",encoding="utf-8-sig") as f:
            f.write(script)
    except (KeyError,ValueError,TypeError,OSError,subprocess.CalledProcessError) as exc:
        raise SystemExit(f"字幕未导出 / {exc}")
