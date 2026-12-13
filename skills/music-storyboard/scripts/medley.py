"""Join selected local songs and rebase timed captions on an exact 48 kHz clock."""
import argparse
import json
from pathlib import Path
import re
import tempfile
import wave

import mix_video
from score import source_digest
import subtitles


def srt(path):
    def millis(time):
        h,m,s,ms = map(int,re.split("[:,.]",time))
        if min(h,m,s,ms)<0 or max(m,s)>=60 or ms>=1000:
            raise ValueError("字幕时间格式错误")
        return ((h*60+m)*60+s)*1000+ms
    if not path:
        return []
    rows = []
    for block in re.split(r"\n\s*\n",path.read_text(encoding="utf-8-sig").strip()):
        lines = block.splitlines()
        if not lines:
            continue
        if lines[0].isdigit():
            lines = lines[1:]
        if len(lines)<2:
            raise ValueError("字幕格式不完整")
        a,b = map(millis,lines[0].split(" --> "))
        if a>=b or rows and a<rows[-1][1]:
            raise ValueError("字幕重叠或倒序")
        rows.append((a,b," ".join(lines[1:])))
    return rows


def join(plan,out):
    items = json.loads(plan.read_text(encoding="utf-8-sig"))
    if not isinstance(items,list) or len(items)<2:
        raise ValueError("串烧至少需要两段音源")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        temp = Path(td)
        ready = temp/"ready"
        ready.mkdir()
        parts,labels,cmd,filters = [],[],[],[]
        end = 0
        for i,item in enumerate(items):
            if not isinstance(item,dict) or set(item)-{"audio","start_ms","length_ms","fade_ms","srt"}:
                raise ValueError("检查曲单字段")
            path = (plan.parent/item["audio"]).resolve()
            start,length,fade = item.get("start_ms",0),item.get("length_ms"),item.get("fade_ms",0)
            if (not path.is_file() or type(start) is not int or start<0 or
                (length is not None and (type(length) is not int or length<500)) or
                type(fade) is not int or fade<0 or (not i and fade)):
                raise ValueError("检查音源、时间和首段淡化参数")
            segment = temp/f"{i}.wav"
            limit = ["-t",f"{length/1000:.3f}"] if length is not None else []
            mix_video.ff("-ss",f"{start/1000:.3f}","-i",path,*limit,"-map","0:a:0","-ar",48000,
                         "-ac",2,"-c:a","pcm_s16le","-map_metadata","-1",segment)
            with wave.open(str(segment),"rb") as f:
                count = f.getnframes()
            if count<24000 or length is not None and abs(count-length*48)>1:
                raise ValueError("指定音频不足，检查入点和时长")
            if fade*48>=count or i and fade*48>=parts[-1]["samples"]-parts[-1]["fade_ms"]*48:
                raise ValueError("交叉淡化超过可用素材或三曲重叠")
            begin = end-fade*48
            end = begin+count
            parts.append(dict(file=path.name,sha256=source_digest(path),source_ms=start,
                              start_sample=begin,end_sample=end,samples=count,fade_ms=fade))
            labels.append(srt(plan.parent/item["srt"] if item.get("srt") else None))
            cmd.extend(["-i",segment])
            if i:
                op = f"acrossfade=ns={fade*48}:c1=tri:c2=tri" if fade else "concat=n=2:v=0:a=1"
                filters.append(f"{tail}[{i}:a]{op}[m{i}]")
            tail = "[0:a]" if not i else f"[m{i}]"
        dest = ready/"串烧.wav"
        mix_video.ff(*cmd,"-filter_complex",";".join(filters),"-map",tail,"-c:a","pcm_s16le",dest)
        with wave.open(str(dest),"rb") as f:
            if f.getnframes()!=end:
                raise ValueError("串烧输出采样点数量不符")
        cues = []
        for i,(seg,lines) in enumerate(zip(parts,labels)):
            first = round(seg["start_sample"]/48+seg["fade_ms"]/2)
            stop = round(seg["end_sample"]/48-(parts[i+1]["fade_ms"]/2 if i+1<len(parts) else 0))
            delta = round(seg["start_sample"]/48)-seg["source_ms"]
            for a,b,text in lines:
                x,y = max(first,a+delta),min(stop,b+delta)
                if x<y:
                    cues.append(dict(ms=x,end_ms=y,text=text,trimmed=(x!=a+delta or y!=b+delta)))
        record = dict(source=dest.name,source_sha256=source_digest(dest),duration_ms=round(end/48),
                      source_start_ms=0,status="unverified",sample_rate=48000,parts=parts,cues=cues)
        subtitles.write_srt(ready/"歌词字幕.srt",subtitles.cues(record,record))
        (ready/"lyrics-review.json").write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf8")
        return mix_video.publish(ready,out)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan",type=Path)
    p.add_argument("--out",type=Path,required=True)
    args = p.parse_args()
    print(join(args.plan,args.out).resolve())
