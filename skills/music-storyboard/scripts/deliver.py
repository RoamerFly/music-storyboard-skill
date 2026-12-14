"""Export a visual prompt, a matching clip and clip-relative subtitles when available."""
import argparse
import itertools
import json
from pathlib import Path
import subprocess
import tempfile
import wave

import direct
import direction
import highlights
import subtitles
import stems
from score import source_digest


def render_prompt(score, plan, shots, first, end):
    origin = shots[first]["start"]
    duration = shots[end-1]["end"] - origin
    blocks = [f"{duration/1000:g} 秒。{plan['lock'].strip()}"]
    for item, shot in zip(plan["shots"][first:end], shots[first:end]):
        lines = list(direct.ranges(shot, origin))
        label, opening = lines[0].split("　", 1)
        lines[0] = f"{label}　{item['scene'].strip()} {opening}"
        blocks.append("\n".join(lines))
    result = "\n\n".join(blocks) + "\n"
    direct.require(not direct.SOUND_CUE.search(result), "提示词中仍含声音指令")
    direct.check_lyrics(score, result)
    return result


def visual_prompt(score, plan):
    shots = direct.compile_plan(score, plan)
    return render_prompt(score, plan, shots, 0, len(shots))


def prompt_files(score, plan, max_clip_ms=None):
    return group_prompts(score, plan, direct.compile_plan(score, plan), max_clip_ms)


def group_prompts(score, plan, shots, max_clip_ms):
    """Keep whole shots in order. Minimize part count, then duration variance."""
    if max_clip_ms is not None:
        direct.require(type(max_clip_ms) is int and max_clip_ms > 0, "单段上限须为正整数毫秒")
    if max_clip_ms is None or max_clip_ms >= score["duration_ms"]:
        return {"视频提示词.txt": render_prompt(score, plan, shots, 0, len(shots))}
    # Each entry is (number of parts, sum of squared durations, previous cut).
    dp = [(0, 0, 0)]
    for i, shot in enumerate(shots):
        best = None
        for j in range(i, -1, -1):
            length = shot["end"] - shots[j]["start"]
            if length > max_clip_ms:
                break
            count, cost, _ = dp[j]
            candidate = count + 1, cost + length**2, j
            if best is None or candidate < best:
                best = candidate
        if best is None:
            raise ValueError(f"第 {i+1} 镜超过 {max_clip_ms} 毫秒，请在动作收势处拆镜并补写新镜开场")
        dp.append(best)
    cuts = [len(shots)]
    while cuts[-1]:
        cuts.append(dp[cuts[-1]][2])
    cuts.reverse()
    return {f"视频提示词-{i:02}.txt": render_prompt(score, plan, shots, a, b)
            for i, (a, b) in enumerate(zip(cuts, cuts[1:]), 1)}


def export_performance(ready, wav, score, plan, rows, stems_dir=None):
    """Only opted-in takes get separate media. All timestamps in cues are shot-local."""
    shots = direct.compile_plan(score,plan)
    takes = [(i,s) for i,s in enumerate(shots,1) if s["role"]=="singer"]
    if not takes:
        if stems_dir:
            raise ValueError("仅有 singer 镜头时可导出分镜人声")
        return
    folder = ready/"演唱镜头"
    folder.mkdir()
    manifest = []
    with wave.open(str(wav),"rb") as src:
        rate = src.getframerate()
        for index,shot in takes:
            stem = f"shot-{index:02}"
            a,b = shot["start"],shot["end"]
            low,high = round(a*rate/1000),round(b*rate/1000)
            src.setpos(low)
            with wave.open(str(folder/(stem+".wav")),"wb") as dst:
                dst.setparams(src.getparams())
                dst.writeframes(src.readframes(high-low))
            (folder/(stem+".txt")).write_text(shot["prompt"]+"\n",encoding="utf-8")
            local = [(max(x,a)-a,min(y,b)-a,t) for x,y,t in rows if x<b and y>a]
            subtitles.write_srt(folder/(stem+".srt"),local)
            manifest.append(dict(shot=index,stem=stem,start_ms=a,end_ms=b,
                                 source_start_ms=shot["source_start_ms"],duration_ms=b-a,
                                 crosses_caption=any(x<a<y or x<b<y for x,y,_ in rows)))
    if stems_dir:
        voice = stems.verified(stems_dir,"人声.wav",wav)
        with wave.open(str(voice),"rb") as src:
            rate = src.getframerate()
            for item in manifest:
                low,high = (round(item[k]*rate/1000) for k in ("start_ms","end_ms"))
                src.setpos(low)
                item["vocals"] = item["stem"]+"-vocals.wav"
                with wave.open(str(folder/item["vocals"]),"wb") as dst:
                    dst.setparams(src.getparams())
                    dst.writeframes(src.readframes(high-low))
    (folder/"shots.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")


def deliver(audio, work, out, plan=None, fmt="wav", fade_in=0, fade_out=0, stems_dir=None,
            singer_kit=False, max_clip_ms=None):
    score = direct.read(work / "score.json")
    if not audio.is_file() or audio.name != score["source"]:
        raise ValueError("原始文件与分析记录不匹配，请确认歌曲或重新分析")
    if score.get("source_sha256") and source_digest(audio) != score["source_sha256"]:
        raise ValueError("同名素材内容已改变，请重新分析并核对歌词时间")
    start, length = score["source_start_ms"], score["duration_ms"]
    if score.get("requested_ms", length) != length:
        raise ValueError("选段超出原曲，请提前起点并重新分析")
    if fmt not in ("wav", "mp3"):
        raise ValueError("仅支持 wav 或 mp3")
    review = subtitles.read_review(work, score)
    rows = subtitles.cues(score, review)
    context = subtitles.reviewed_score(score, rows, review)
    storyboard = direct.read(plan or work / "plan.json")
    shots = direct.compile_plan(context, storyboard)
    prompts = group_prompts(context, storyboard, shots, max_clip_ms)
    for note in direction.audit(storyboard, shots)["warnings"]:
        print(f"复核第 {note['shot']} 镜 {note['ms']} ms / {note['message']}")
    if review.get("status")=="instrumental" and any(
            s.get("role")=="singer" for s in storyboard["shots"]):
        raise ValueError("选段已标为无人声，请核对歌手镜头或选择演唱版")
    if rows and review.get("status", "unverified") == "unverified":
        print("字幕依据本地时间和文本，尚未通过官方来源核对。")
    if not rows and review.get("status") != "instrumental":
        print("没有可用的歌词时间，未生成字幕。请检查选段是否为纯音乐。")
    if not out.name or out.name == ".." or out.resolve() == work.resolve():
        raise ValueError("请选择独立的成品目录")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".score-") as temp:
        temp = Path(temp)
        wav = highlights.cut(audio, temp, start, length, fade_in, fade_out,
                             make_mp3=fmt == "mp3")
        source = wav.with_suffix("." + fmt)
        if fmt == "mp3":
            pcm = subprocess.check_output(["ffmpeg", "-v", "error", "-nostdin", "-i",
                str(source), "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"])
            if abs(len(pcm) / 32 - length) > 1:
                raise ValueError("MP3 解码长度不符，请改用 WAV")
        ready = temp / "ready"
        ready.mkdir()
        for name, prompt in prompts.items():
            (ready / name).write_text(prompt, encoding="utf-8")
        subtitles.write_srt(ready / "歌词字幕.srt", rows)
        if singer_kit or stems_dir:
            export_performance(ready,wav,context,storyboard,rows,stems_dir)
        source.rename(ready / ("配乐." + fmt))
        for number in itertools.count(1):
            dest = out if number == 1 else out.with_name(f"{out.name}-v{number:02}")
            if dest.exists() or dest.is_symlink():
                continue
            try:
                ready.rename(dest)
                return dest
            except FileExistsError:
                continue


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path, help="original file used with score.py")
    parser.add_argument("work", type=Path, help="directory with score.json and plan.json")
    parser.add_argument("out", type=Path, help="new delivery directory")
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--max-clip-ms", type=int, help="group whole shots into standalone prompts up to this duration")
    parser.add_argument("--singer-kit", action="store_true", help="also export per-singer postproduction files")
    parser.add_argument("--stems-dir",type=Path,help="export synchronized isolated vocals per singer shot")
    parser.add_argument("--format", choices=("wav", "mp3"), default="wav", dest="fmt")
    parser.add_argument("--fade-in", type=int, default=0, help="milliseconds")
    parser.add_argument("--fade-out", type=int, default=0, help="milliseconds")
    try:
        dest = deliver(**vars(parser.parse_args()))
        print(dest.resolve())
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"导出失败，请检查素材和分镜 / {exc}")
