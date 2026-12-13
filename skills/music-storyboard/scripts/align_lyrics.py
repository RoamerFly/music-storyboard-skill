"""Optional local, transcript-constrained Chinese singing timestamp estimates."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import tempfile

import subtitles
import karaoke
import stems
from mix_video import publish
from score import source_digest


def acoustic(audio, model, threads, reference=None):
    import numpy as np
    import torch
    import torchaudio
    import onnxruntime as ort
    torch.set_num_threads(threads)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = threads
    session = ort.InferenceSession(str(model),opts,providers=["CPUExecutionProvider"])
    meta = session.get_modelmeta().custom_metadata_map
    if (meta.get("model_type")!="sense_voice_ctc" or meta.get("lfr_window_size")!="7"
            or meta.get("lfr_window_shift")!="6" or meta.get("normalize_samples")!="0"):
        raise ValueError("需要带前端参数的 SenseVoice CTC ONNX，LFR 7/6")
    raw = subprocess.check_output(["ffmpeg","-v","error","-nostdin","-i",str(audio.resolve()),
                    "-map","0:a:0","-vn","-ac","1","-ar","16000","-f","s16le","pipe:1"])
    if not 16000<=len(raw)<=180*32000+64:
        raise ValueError("请按 0.5–180 秒选段分别校词")
    wave = torch.frombuffer(bytearray(raw),dtype=torch.int16).float().reshape(1,-1)
    if wave.abs().max()<10:
        raise ValueError("输入为静音")
    if reference is not None:
        preview = subprocess.check_output(["ffmpeg","-v","error","-nostdin","-i",str(reference.resolve()),
                                          "-ac","1","-ar","16000","-f","s16le","pipe:1"])
        ref = torch.frombuffer(bytearray(preview),dtype=torch.int16).float().reshape(1,-1)
        n = min(ref.shape[-1],wave.shape[-1])
        if abs(ref.shape[-1]-wave.shape[-1])>16 or torch.cosine_similarity(
                ref[:,:n],wave[:,:n],dim=1).item()<.95:
            raise ValueError("混音与工程试听片段不同步，请核对版本和选段")
    fbank = torchaudio.compliance.kaldi.fbank(wave,num_mel_bins=80,sample_frequency=16000,
                frame_length=25,frame_shift=10,dither=0,window_type="hamming",energy_floor=0)
    n = len(fbank)
    frames = torch.arange(0,n,6)[:,None]+torch.arange(-3,4)
    x = fbank[frames.clamp(0,n-1)].reshape(1,-1,560).numpy()
    x = (x+np.fromstring(meta["neg_mean"],sep=",",dtype=np.float32))*np.fromstring(
        meta["inv_stddev"],sep=",",dtype=np.float32)
    def arg(x):
        return np.array([int(x)],dtype=np.int32)
    scores = session.run(["logits"],dict(x=x,x_length=arg(x.shape[1]),
             language=arg(meta["lang_zh"]),text_norm=arg(meta["without_itn"])))[0][0,4:]
    if scores.shape!=(x.shape[1],int(meta["vocab_size"])) or not np.isfinite(scores).all():
        raise ValueError("模型输出与预期不符")
    return scores,round(len(raw)/32)


def forced_path(frames, ids):
    """Viterbi in CTC topology. Index zero is blank. Equal neighbors need a gap."""
    states = [0]
    for token in ids:
        states.extend((token,0))
    prev = [-math.inf]*len(states)
    prev[0] = 0.
    trace = []
    for row in frames:
        curr,pointers = [],[]
        for i,token in enumerate(states):
            skip = i>1 and token and states[i-2]!=token
            left = max(0,i-(2 if skip else 1))
            source = max(range(left,i+1),key=prev.__getitem__)
            curr.append(prev[source]+float(row[token]))
            pointers.append(source)
        trace.append(pointers)
        prev = curr
    end = max((len(prev)-2,len(prev)-1),key=prev.__getitem__)
    if not math.isfinite(prev[end]):
        raise ValueError("字数超过可用声学帧，请检查重复字和分句边界")
    positions = [[] for _ in ids]
    for t in reversed(range(len(trace))):
        if end%2:
            positions[end//2].append(t)
        end = trace[t][end]
    return [min(span) for span in positions]


def align_rows(rows, logits, vocab):
    # Each line is bounded by reviewed times. No inferred duration for a phoneme.
    result = []
    for index,(a,b,text) in enumerate(rows,1):
        chars = subtitles.normalized(text)
        if not chars or any(not "\u3400"<=c<="\u9fff" or not vocab.get(c) for c in chars):
            raise ValueError(f"第 {index} 行含未支持字符，请检查中文唱词或保留行级字幕")
        ids = [vocab[c] for c in chars]
        first = max(0,round(a/60))
        window = logits[first:math.ceil(b/60)]
        positions = forced_path(window,ids)
        words = []
        for i,pos in enumerate(positions):
            row = window[pos]
            peak = int(row.argmax())
            ms = min(b-1,max(a,60*(first+pos)))
            margin = float(row[ids[i]]-row[peak])
            words.append(dict(char=chars[i],ms=ms,top_match=peak==ids[i],
                              logit_gap=round(abs(margin),3),review=peak!=ids[i]))
        result.append(dict(ms=a,end_ms=b,text=text,words=words))
    return result


def combine(lines, vocals, lock_lines):
    for i,line in enumerate(lines):
        def cost(words):
            return (sum(w["review"] for w in words),sum(w["logit_gap"] for w in words))
        mix = line["words"]
        other = vocals[i]["words"] if vocals else []
        use_vocal = bool(other and cost(other)<cost(mix))
        line["basis"] = "vocals" if use_vocal else "mix"
        line["words"] = [dict(w) for w in (other if use_vocal else mix)]
        for j,w in enumerate(line["words"]):
            w["mix_ms"] = mix[j]["ms"]
            issues = [] if w["top_match"] else ["weak"]
            if other:
                w["vocal_ms"] = other[j]["ms"]
                if abs(w["mix_ms"]-w["vocal_ms"])>=120:
                    issues.append("disagreement")
            if j==0:
                if abs(w["ms"]-line["ms"])>=180:
                    issues.append("line_start")
                if lock_lines:
                    w["ms"] = line["ms"]
            elif w["ms"]-line["words"][j-1]["ms"]<100:
                issues.append("crowded")
            w["issues"] = issues
            w["review"] = bool(issues)
    return lines


def align(audio, work, model, tokens, out, threads=4, stems_dir=None,lock_lines=False):
    if not 1<=threads<=64 or not out.name or out.name=="..":
        raise ValueError("请检查线程数与输出目录")
    score = json.loads((work/"score.json").read_text(encoding="utf-8-sig"))
    review = subtitles.read_review(work,score)
    rows = subtitles.cues(score,review)
    if not rows:
        raise ValueError("缺少已校时的原文行，请先核对唱词")
    vocab = {}
    for line in tokens.read_text(encoding="utf-8-sig").splitlines():
        if line.strip():
            token,idx = line.rsplit(" ",1)
            vocab[token] = int(idx)
    logits,duration = acoustic(audio,model,threads,work/"excerpt.wav")
    if (abs(duration-score["duration_ms"])>1 or not vocab or
            min(vocab.values())<0 or max(vocab.values())!=logits.shape[1]-1):
        raise ValueError("人声时长或词表与工程不符")
    lines = align_rows(rows,logits,vocab)
    del logits
    vocals = []
    if stems_dir:
        voice = stems.verified(stems_dir,"人声.wav",audio)
        logits,other_duration = acoustic(voice,model,threads)
        if abs(other_duration-duration)>1:
            raise ValueError("人声时长不一致")
        vocals = align_rows(rows,logits,vocab)
    combine(lines,vocals,lock_lines)
    words = [w for line in lines for w in line["words"]]
    check = sum(w["review"] for w in words)
    report = dict(version=1,source_start_ms=score["source_start_ms"],duration_ms=score["duration_ms"],
                  input_sha256=source_digest(audio),lyrics_status=review.get("status","unverified"),
                  frame_ms=60,word_count=len(words),review_count=check,lines=lines,
                  line_starts_locked=lock_lines)
    out.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        ready = Path(td)/"ready"
        ready.mkdir()
        (ready/"words.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
        (ready/"逐字字幕.ass").write_text(karaoke.render(report),encoding="utf-8-sig")
        print(f"共 {len(words)} 字，建议优先复听 {check} 个字。全部时刻为候选。")
        return publish(ready,out)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio",type=Path,help="trimmed master WAV for this project")
    p.add_argument("--stems-dir",type=Path,help="compare the corresponding isolated vocals")
    p.add_argument("--lock-lines",action="store_true",help="use reviewed line starts for first characters")
    p.add_argument("work",type=Path,help="score.json and optional lyrics-review.json")
    p.add_argument("--model",type=Path,required=True)
    p.add_argument("--tokens",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--threads",type=int,default=4)
    try:
        print(align(**vars(p.parse_args())).resolve())
    except (OSError,ValueError,KeyError,IndexError,ImportError,RuntimeError,subprocess.CalledProcessError) as exc:
        raise SystemExit(f"逐字校时未完成 / {exc}")
