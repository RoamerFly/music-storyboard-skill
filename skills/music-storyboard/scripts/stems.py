"""Optional local HDemucs separation of an already selected excerpt. No downloads."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import wave

from mix_video import publish
from score import source_digest


def verified(folder, name, audio):
    record = json.loads((folder/"stems.json").read_text(encoding="utf-8-sig"))
    path = folder/name
    if (record["source_sha256"]!=source_digest(audio) or
            record.get("tracks",{}).get(name)!=source_digest(path)):
        raise ValueError("分轨与当前选段不匹配或分轨已改变，请从同一 WAV 重新分离")
    if name=="人声.wav" and record.get("weak_vocals"):
        raise ValueError("分离人声过弱，请先复听，逐字校时可省略 --stems-dir 仅使用原混音")
    return path


def split(audio, weights, out, threads=4, drums=False):
    if not audio.is_file() or not weights.is_file() or not out.name or out.name=="..":
        raise ValueError("检查输入音频、分离权重和新输出目录")
    if not 1<=threads<=64:
        raise ValueError("CPU 线程数需在 1–64 之间")
    import torch
    import torchaudio
    torch.set_num_threads(threads)
    sr = 44100
    raw = subprocess.check_output(["ffmpeg","-v","error","-nostdin","-i",str(audio.resolve()),
            "-map","0:a:0","-vn","-ar",str(sr),"-ac","2","-f","f32le","pipe:1"])
    mix = torch.frombuffer(bytearray(raw),dtype=torch.float32).view(-1,2).T.contiguous()
    size = mix.shape[-1]
    if size < sr//2 or not mix.isfinite().all() or mix.abs().max()<1e-5:
        raise ValueError("音频过短、无效或静音")
    model = torchaudio.models.hdemucs_high(sources=["drums","bass","other","vocals"])
    model.load_state_dict(torch.load(weights,map_location="cpu",weights_only=True))
    model.eval()
    chunk, overlap = 8*sr, sr
    accum = torch.zeros((2,2,size))
    total = torch.zeros(size)
    ramp = torch.linspace(0,1,overlap)
    with torch.inference_mode():
        for i in range(0,size,chunk-overlap):
            x = mix[:,i:i+chunk]
            n = x.shape[-1]
            mean = x.mean()
            scale = x.mean(0).std().clamp_min(1e-5)
            model_input = torch.nn.functional.pad((x-mean)/scale,(0,chunk-n))
            stems = model(model_input.unsqueeze(0))[0,[3,0],:,:n]*scale
            weights_t = torch.ones(n)
            if i:
                weights_t[:overlap] = ramp
            if i+n<size:
                weights_t[-overlap:] = ramp.flip(0)
            accum[:,:,i:i+n] += stems*weights_t
            total[i:i+n] += weights_t
            if i+n==size:
                break
    voice,kit = accum/total.clamp_min(1e-6)
    tracks = {"人声.wav":voice,"伴奏.wav":mix-voice}
    if drums:
        tracks["鼓组.wav"] = kit
    if not all(t.isfinite().all() for t in tracks.values()):
        raise ValueError("模型生成非有限采样")
    peak = max(float(t.abs().max()) for t in tracks.values())
    gain = min(1.,.999/max(peak,1e-6))
    report = dict(source_sha256=source_digest(audio),sample_rate=sr,frames=size,
                  duration_ms=round(size*1000/sr),gain=gain,
                  rms={k:float((v*gain).square().mean().sqrt()) for k,v in tracks.items()})
    ratio = float(voice.square().mean().sqrt()/mix.square().mean().sqrt())
    report.update(vocal_mix_ratio=ratio,weak_vocals=ratio<.03)
    if report["weak_vocals"]:
        print("人声强度低于混音 RMS 的 3%，请检查无人声、合成音色或分离失败")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        ready = Path(td)/"ready"
        ready.mkdir()
        for name,x in tracks.items():
            pcm = (x.T.contiguous()*gain*32767).round().short().numpy().astype("<i2")
            with wave.open(str(ready/name),"wb") as f:
                f.setparams((2,2,sr,0,"NONE",""))
                f.writeframes(pcm.tobytes())
        report["tracks"] = {name:source_digest(ready/name) for name in tracks}
        (ready/"stems.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf8")
        return publish(ready,out)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio",type=Path,help="exact mix for this clip, already trimmed")
    p.add_argument("--weights",type=Path,required=True,help="local hdemucs_high_trained.pt")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--threads",type=int,default=4)
    p.add_argument("--drums",action="store_true",help="additional drum stem for beat detection")
    try:
        print(split(**vars(p.parse_args())).resolve())
    except (OSError,ImportError,ValueError,RuntimeError,subprocess.CalledProcessError) as exc:
        raise SystemExit(f"分离未完成 / {exc}")
