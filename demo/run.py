"""Generate demo inputs, a self-contained listening page and a clean delivery."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/music-storyboard/scripts"))
import deliver
import direct
import score


def main():
    work = ROOT / "build/demo"
    work.mkdir(parents=True, exist_ok=True)
    track = work / "platform.wav"
    subprocess.run([sys.executable, str(ROOT / "demo/compose.py"), str(track)], check=True)
    analysis = score.analyze(track, work)
    review = {key: analysis[key] for key in ("source", "source_start_ms", "duration_ms")}
    direct.save(work / "lyrics-review.json", dict(review, status="instrumental"))
    plan_path = ROOT / "demo/plan.json"
    plan = direct.read(plan_path)
    direct.export(work, analysis, plan, direct.compile_plan(analysis, plan), soundtrack=track)
    out = deliver.deliver(track, work, ROOT / "build/output", plan=plan_path)
    print("Preview:", work / "listen.html")
    print("Delivery:", out)


if __name__ == "__main__":
    main()
