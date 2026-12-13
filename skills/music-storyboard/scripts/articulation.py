"""Offline Mandarin pronunciation hints and local, opt-in mouth timing previews."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import karaoke
import mix_video
from score import source_digest
import stems
import visual_cues
import vocal_review


def syllables(line):
    from pypinyin import pinyin,Style
    from pypinyin.contrib.tone_convert import to_initials,to_finals
    chars = "".join(w["char"] for w in line["words"])
    readings = pinyin(chars,style=Style.NORMAL,errors=lambda text:list(text))
    if len(readings)!=len(chars):
        raise ValueError("无法逐字解析读音")
    for w,reading in zip(line["words"],readings):
        py = w.get("pinyin",reading[0])
        if not isinstance(py,str) or not py.isalpha() or not py.isascii():
            yield None
        else:
            yield (py,to_initials(py,strict=True),to_finals(py,strict=True))


def analyse(data,review,voice):
    import numpy as np
    pcm = np.frombuffer(subprocess.check_output(["ffmpeg","-v","error","-nostdin","-i",str(voice),
            "-ac","1","-ar","16000","-f","s16le","pipe:1"]),dtype="<i2").astype(float)
    fps = review["fps"]
    windows = review["ranges"]
    frames = {r["start_frame"]+i:(value,r["voice"][i]) for r in windows for i,value in enumerate(r["opening"])}
    out = []
    for line in data["lines"]:
        stops = [w["ms"] for w in line["words"][1:]]+[line["end_ms"]]
        for w,end,pron in zip(line["words"],stops,syllables(line)):
            start = w["ms"]
            mark = dict(char=w["char"],ms=start,end_ms=end,review=bool(w.get("review")))
            out.append(mark)
            if pron is None:
                mark.update(status="unsupported")
                continue
            py,initial,final = pron
            mark.update(pinyin=py,initial=initial,final=final)
            # Search for a sustained low-band voiced onset. No uniform splitting.
            points = []
            for t in range(start,min(start+200,end-25),10):
                seg = pcm[t*16:t*16+400]
                if len(seg)!=400:
                    continue
                spectrum = abs(np.fft.rfft(seg*np.hanning(400)))**2
                power = sum(spectrum[2:36])
                points.append((t,power,power/max(1,sum(spectrum[2:]))))
            peak = max((p for _,p,_ in points),default=0)
            strong = [ratio>.5 and p>max(1e7,peak*.2) for _,p,ratio in points]
            onset = next((points[i][0] for i in range(len(points)-1) if strong[i] and strong[i+1]),None)
            mark.update(vowel_candidate_ms=onset)
            if onset is None or not final:
                mark.update(status="weak_audio")
                continue
            a,b = round(onset*fps/1000),round(end*fps/1000)
            observed = [frames[i][0] for i in range(a,b) if i in frames and
                        frames[i][0] is not None and frames[i][1]>.12]
            if len(observed)<2:
                mark.update(status="not_visible")
                continue
            suspect = []
            if initial in ("b","p","m"):
                before = [frames[n][0] for n in range(round(start*fps/1000)-2,a+1)
                          if n in frames and frames[n][0] is not None]
                if before and min(before)>.4:
                    suspect.append("双唇音前未见闭合")
            if final.startswith(("a","ia","ua")) and max(observed)<.4:
                suspect.append("开口韵母张口较小")
            if w.get("review"):
                suspect.append("字头待复听")
            mark.update(status="review" if suspect else "observed",visible_frames=len(observed),
                        max_open=round(max(observed),3),issues=suspect)
    return out


def patch(video,dest,settings,fps):
    """Feather an explicitly reviewed donor interval into one stable, uncut shot."""
    src = mix_video.video_info(video,1)
    stream = next(s for s in mix_video.probe(video)["streams"] if s["index"]==src["stream"])
    count = int(stream["nb_frames"])
    a,b,shift = (settings[k] for k in ("start_frame","end_frame","donor_offset"))
    if (settings["video_sha256"]!=source_digest(video) or settings.get("confirmed") is not True
            or any(type(i) is not int for i in (a,b,shift)) or
            not 0<=a<b<=count or not 0<=a+shift<b+shift<=count or
            not 0<abs(shift)<=fps*.25 or b-a>fps or
            abs(count*1000/fps-src["duration_ms"])>1):
        raise ValueError("需要已审看的单镜头、正确帧率和素材摘要，局部修正最多一秒，偏移不超过 250 ms")
    x,y,r,d = visual_cues.region(settings["roi"])
    if (r-x)*(d-y)>.12:
        raise ValueError("修正窗口过大")
    w,h = src["width"],src["height"]
    x,y,r,d = [round(i*j/2)*2 for i,j in zip((x,y,r,d),(w,h,w,h))]
    if min(r-x,d-y)<8:
        raise ValueError("修正框过小")
    # Alpha tapers around the region. Main time and audio never change.
    filt = (f"[0:v]setpts=PTS-STARTPTS,split[main][take];"
            f"[take]trim=start_frame={a+shift}:end_frame={b+shift},"
            f"setpts=PTS-STARTPTS+{a}/{fps}/TB,crop={r-x}:{d-y}:{x}:{y},format=yuva444p,"
            "geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':"
            "a='255*clip((1-pow((X-W/2)/(W/2),2)-pow((Y-H/2)/(H/2),2))*3,0,1)'[roi];"
            f"[main][roi]overlay={x}:{y}:eof_action=pass:enable='between(n,{a},{b-1})'[out]")
    mix_video.ff("-i",video,"-filter_complex",filt,"-map","[out]","-map","0:a?",
                 "-c:v","libx264","-crf",14,"-pix_fmt","yuv420p","-c:a","copy",dest)
    info = next(s for s in mix_video.probe(dest)["streams"] if s["codec_type"]=="video")
    if int(info["nb_frames"])!=count:
        raise ValueError("局部修正帧数错误")


def run(args):
    voice = stems.verified(args.stems_dir,"人声.wav",args.audio)
    data = json.loads(args.words.read_text(encoding="utf-8-sig"))
    report = json.loads(args.report.read_text(encoding="utf-8-sig"))
    duration = mix_video.video_info(args.video,1)["duration_ms"]
    karaoke.check(data,duration)
    if (data["input_sha256"]!=source_digest(args.audio) or report["video_sha256"]!=source_digest(args.video)
            or report["voice_sha256"]!=source_digest(voice)):
        raise ValueError("音源、画面或报告不一致")
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as td:
        ready = Path(td)/"output"
        ready.mkdir()
        result = dict(method="pinyin_and_acoustic_hint",marks=analyse(data,report,voice))
        if args.patch:
            edit = json.loads(args.patch.read_text(encoding="utf-8-sig"))
            x,y,right,bottom = visual_cues.region(edit["roi"])
            if not any(r["start_frame"]<=edit["start_frame"]+min(0,edit["donor_offset"])
                       and r["roi"][0]-.01<=x<right<=r["roi"][2]+.01
                       and r["roi"][1]-.01<=y<bottom<=r["roi"][3]+.01
                       and edit["end_frame"]+max(0,edit["donor_offset"])<=r["end_frame"] for r in report["ranges"]):
                raise ValueError("修正或取样超出演唱镜头")
            dst = ready/"局部试修.mp4"
            patch(args.video,dst,edit,report["fps"])
            after = vocal_review.check(dst,voice,report["fps"],report["ranges"])
            vocal_review.save(ready/"试修复核.json",after)
            result.update(patch=edit,after=analyse(data,after,voice))
        vocal_review.save(ready/"声韵母复核.json",result)
        return mix_video.publish(ready,args.out)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("video","audio","words","report"):
        p.add_argument(key,type=Path)
    p.add_argument("--stems-dir",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--patch",type=Path)
    print(run(p.parse_args()).resolve())
