"""Synthetic vowel control for local separation. No pretrained files bundled."""
from pathlib import Path
import argparse
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/music-storyboard/scripts"))
sys.path.insert(0,str(ROOT/"demo"))
import stage
import stems


def decode(path):
    return np.frombuffer(subprocess.check_output(["ffmpeg","-v","error","-i",str(path),
        "-ar","44100","-ac","2","-f","f32le","pipe:1"]),dtype="<f4").astype(np.float64)


def ratio(raw,target):
    a = raw-raw.mean()
    y = target-target.mean()
    proj = y*np.dot(a,y)/np.dot(y,y)
    return 10*np.log10(np.dot(proj,proj)/max(1e-20,np.dot(a-proj,a-proj)))


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("weights",type=Path)
    p.add_argument("--voice",type=Path,help="optional isolated mono speech or singing reference")
    args = p.parse_args()
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        mix,dry = tmp/"mix.wav",tmp/"dry.wav"
        if args.voice:
            dry = args.voice
            subprocess.run([sys.executable,str(ROOT/"demo/compose.py"),str(tmp/"music.wav")],check=True)
            subprocess.run(["ffmpeg","-v","error","-nostdin","-i",str(dry),
                "-stream_loop","-1","-i",str(tmp/"music.wav"),"-filter_complex",
                "[0:a]aresample=44100,aformat=channel_layouts=stereo[v];[1:a]aresample=44100,aformat=channel_layouts=stereo[m];[v][m]amix=inputs=2:duration=first",
                "-c:a","pcm_s16le",str(mix)],check=True)
        else:
            stage.song(mix,dry)
        root = stems.split(mix,args.weights,tmp/"stems",threads=3)
        x,y,z = decode(mix),decode(dry),decode(root/"人声.wav")
        print(f"SI-SDR mix {ratio(x,y):.2f} dB, separated {ratio(z,y):.2f} dB")
        print(f"length {len(z)//2} samples/channel, vocal/mix RMS {np.linalg.norm(z)/np.linalg.norm(x):.4f}")
