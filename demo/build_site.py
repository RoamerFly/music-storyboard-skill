"""Build the public player solely from the tracked original score and example plan."""
import array
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/music-storyboard/scripts"))
import deliver
import direct


def main():
    site = ROOT/"site"
    site.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        audio = Path(tmp)/"platform.wav"
        subprocess.run([sys.executable, str(ROOT/"demo/compose.py"), str(audio)],check=True)
        with wave.open(str(audio)) as src:
            assert src.getnchannels()==1 and src.getsampwidth()==2
            n = src.getnframes()
            duration = round(1000*n/src.getframerate())
            pcm = array.array("h",src.readframes(n))
            if sys.byteorder!="little":
                pcm.byteswap()
        plan = direct.read(ROOT/"demo/plan.json")
        track = dict(duration_ms=duration,source_start_ms=0,fps=24)
        shots = direct.compile_plan(track,plan)
        levels = []
        for i in range(180):
            group = pcm[i*n//180:(i+1)*n//180]
            levels.append((sum(x*x for x in group)/len(group))**.32)
        data = dict(title=plan["title"],duration=duration,levels=[round(x/max(levels)*100) for x in levels],
                    full=deliver.visual_prompt(track,plan).strip(),shots=[])
        for i,shot in enumerate(shots):
            data["shots"].append(dict(name=shot["name"],start=shot["start"],end=shot["end"],
                prompt=deliver.render_prompt(track,plan,shots,i,i+1).strip(),
                actions=list(direct.ranges(shot,0))))
        (site/"platform.wav").write_bytes(audio.read_bytes())
        subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-i",str(audio),
                        "-map_metadata","-1","-c:a","aac","-b:a","64k",
                        "-movflags","+faststart",str(site/"preview.m4a")],check=True)
        (site/"score.js").write_text("const score = "+json.dumps(data,ensure_ascii=False,indent=2)+"\n",
                                     encoding="utf8",newline="\n")


if __name__=="__main__":
    main()
