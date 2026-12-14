import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT/"skills/music-storyboard/scripts"
sys.path.insert(0,str(SCRIPTS))
import deliver
import direct
import dynamics
import score


class Profiles(unittest.TestCase):
    def setUp(self):
        self.track = dict(fps=24,source_start_ms=0,duration_ms=15000)
        self.plan = direct.read(ROOT/"demo/plan.json")

    def parts(self, **limits):
        return deliver.prompt_files(self.track,self.plan,profile=limits)

    def test_unreachable_intermediate_and_dead_end(self):
        # 4, 6 and 5 second shots. The first two must form a single clip.
        parts = self.parts(allowed_ms=[5000,10000])
        self.assertEqual(len(parts),2)
        self.assertTrue(parts["视频提示词-01.txt"].startswith("10 秒"))
        self.assertIn("首帧",parts["视频提示词-02.txt"])
        # Taking the longest possible prefix would leave an unsupported 5 s tail.
        parts = self.parts(allowed_ms=[4000,10000,11000])
        self.assertTrue(parts["视频提示词-01.txt"].startswith("4 秒"))
        self.assertTrue(parts["视频提示词-02.txt"].startswith("11 秒"))
        with self.assertRaisesRegex(ValueError,"第 3 镜"):
            self.parts(allowed_ms=[10000])

    def test_multiple_limits_and_no_truncation(self):
        split = self.parts(max_shots=1)
        self.assertEqual(len(split),3)
        longest = max(map(len,split.values()))
        self.assertEqual(self.parts(max_shots=1,max_chars=longest),split)
        self.assertEqual(self.parts(max_events=3),split)
        with self.assertRaisesRegex(ValueError,"精简至少 1 个字符"):
            self.parts(max_chars=longest-1,max_shots=1)
        with self.assertRaises(ValueError) as result:
            self.parts(max_shots=1,max_chars=5,max_events=1)
        for index in (1,2,3):
            self.assertIn(f"第 {index} 镜",str(result.exception))

    def test_reference_and_aspect(self):
        self.plan["reference_images"]=0
        self.parts(aspect_ratio="9:16",max_images=0)
        with self.assertRaisesRegex(ValueError,"16:9"):
            self.parts(aspect_ratio="16:9")
        self.plan["lock"] += "参考图中的人物。"
        with self.assertRaisesRegex(ValueError,"参考图"):
            self.parts(max_images=0)
        self.plan["reference_images"]=2
        with self.assertRaisesRegex(ValueError,"最多 1"):
            self.parts(max_images=1)
        self.parts(max_images=2)

    def test_invalid_or_conflicting_limits(self):
        for config in (dict(max_char=100),dict(max_shots=False),dict(max_chars=0),
                       dict(allowed_ms=[]),dict(allowed_ms=[5.0]),dict(max_images=-1),
                       dict(allowed_ms=[5000],max_clip_ms=4000),dict(aspect_ratio="竖屏")):
            with self.subTest(config=config), self.assertRaises(ValueError):
                self.parts(**config)

    def test_preflight_predicts_final_file_lengths(self):
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            audio = work/"song.wav"
            subprocess.run([sys.executable,str(ROOT/"demo/compose.py"),str(audio)],check=True)
            score.analyze(audio,work)
            direct.save(work/"plan.json",self.plan)
            profile = work/"limits.json"
            direct.save(profile,dict(allowed_ms=[4000,6000,5000],max_shots=1,max_chars=400))
            dest = work/"ready"
            cmd = [sys.executable,str(SCRIPTS/"deliver.py"),str(audio),str(work),str(dest),
                   "--profile",str(profile)]
            report = json.loads(subprocess.check_output(cmd+["--check-only"]))
            self.assertFalse(dest.exists())
            subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL)
            self.assertEqual(sum(p["duration_ms"] for p in report["parts"]),15000)
            for p in report["parts"]:
                text = (dest/p["file"]).read_bytes().decode("utf8")
                self.assertEqual(p["chars"],len(text))
            direct.save(profile,dict(max_chars=2))
            with self.assertRaises(ValueError):
                deliver.deliver(audio,work,work/"bad",profile=profile)
            self.assertFalse((work/"bad").exists())


class Dynamics(unittest.TestCase):
    def test_gradual_build_and_fade(self):
        values = [.15+.025*i for i in range(32)]
        result = dynamics.analyze(dict(rms_250ms=values+values[::-1],duration_ms=16000))
        self.assertEqual([(t["kind"],t["start_ms"],t["end_ms"]) for t in result["trends"]],
                         [("build",0,8000),("fade",8000,16000)])

    def test_repeated_pulses_and_isolated_step(self):
        for values in ([.4,0]*32,[0,.6]*32):
            result = dynamics.analyze(dict(rms_250ms=values,duration_ms=16000))
            self.assertFalse(result["changes"] or result["trends"])
        result = dynamics.analyze(dict(rms_250ms=[.1]*32+[.8]*32,duration_ms=16000))
        self.assertFalse(result["trends"])
        self.assertEqual([p["ms"] for p in result["changes"]],[8000])
