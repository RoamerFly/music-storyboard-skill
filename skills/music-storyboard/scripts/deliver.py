"""Export a visual prompt, a matching clip and clip-relative subtitles when available."""
import argparse
import itertools
from pathlib import Path
import re
import subprocess
import tempfile

import direct
import highlights
import subtitles


def visual_prompt(score, plan):
    shots = direct.compile_plan(score, plan)
    blocks = [f"{score['duration_ms']/1000:g} 秒。{plan['lock'].strip()}"]
    for item, shot in zip(plan["shots"], shots):
        lines = list(direct.ranges(shot, 0))
        label, first = lines[0].split("　", 1)
        lines[0] = f"{label}　{item['scene'].strip()} {first}"
        blocks.append("\n".join(lines))
    result = "\n\n".join(blocks) + "\n"
    direct.require(not direct.SOUND_CUE.search(result), "提示词中仍含声音指令")
    # Do not copy full timed lyric lines verbatim into the visual prompt.
    compact = lambda text: re.sub(r"[\W_]", "", text).casefold()
    prompt = compact(result)
    for line in score.get("lrc", []):
        words = compact(line["text"])
        if len(words) >= 6 and words in prompt:
            raise ValueError("提示词复述了整句歌词，请改写成一个可见动作")
    return result


def deliver(audio, work, out, plan=None, fmt="wav", fade_in=0, fade_out=0):
    score = direct.read(work / "score.json")
    if not audio.is_file() or audio.name != score["source"]:
        raise ValueError("原始文件与分析记录不匹配，请确认歌曲或重新分析")
    start, length = score["source_start_ms"], score["duration_ms"]
    if score.get("requested_ms", length) != length:
        raise ValueError("选段超出原曲，请提前起点并重新分析")
    if fmt not in ("wav", "mp3"):
        raise ValueError("仅支持 wav 或 mp3")
    review = subtitles.read_review(work, score)
    rows = subtitles.cues(score, review)
    prompt = visual_prompt(subtitles.reviewed_score(score, rows), direct.read(plan or work / "plan.json"))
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
        (ready / "视频提示词.txt").write_text(prompt, encoding="utf-8")
        subtitles.write_srt(ready / "歌词字幕.srt", rows)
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
    parser.add_argument("--format", choices=("wav", "mp3"), default="wav", dest="fmt")
    parser.add_argument("--fade-in", type=int, default=0, help="milliseconds")
    parser.add_argument("--fade-out", type=int, default=0, help="milliseconds")
    try:
        dest = deliver(**vars(parser.parse_args()))
        print(dest.resolve())
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"导出失败，请检查素材和分镜 / {exc}")
