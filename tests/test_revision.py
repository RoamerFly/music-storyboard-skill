import copy
import math
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/music-storyboard/scripts"))
import deliver
import direct
import direction
import dynamics
import revision
import score


def envelope(values):
    return dynamics.analyze(dict(rms_250ms=values, duration_ms=250*len(values)))


class Envelope(unittest.TestCase):
    def test_steady_silent_short_and_sparse(self):
        for data, status in [([0]*24, "silent"), ([.5]*16, "measured"),
                             ([.5,.8], "short"), ([0,0,0,.8]*6, "sparse"),
                             ([.5]*8+[.9]+[.5]*8, "measured")]:
            result = envelope(data)
            self.assertEqual(result["status"],status)
            self.assertFalse(result["changes"] or result["spans"])

    def test_pause_and_return(self):
        curve = envelope([.5]*12 + [0]*4 + [.5]*12)
        self.assertEqual(curve["spans"], [dict(kind="quiet", start_ms=3000, end_ms=4000)])
        self.assertEqual([(p["ms"],p["kind"]) for p in curve["changes"]],
                         [(3000,"fall"),(4000,"rise")])

    def test_strength_and_relative_boundaries(self):
        for scale in (1,.1):
            curve = envelope([x*scale for x in [.4]*8+[.28]*3+[.65]*3+[.4]*6])
            self.assertEqual([x["kind"] for x in curve["spans"]],["softer","stronger"])
            self.assertIn(2750,[p["ms"] for p in curve["changes"] if p["kind"]=="rise"])

    def test_high_frequency_onsets_and_tails_are_not_kicks(self):
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            for hz, strength, expected in [(800,18000,0),(1400,18000,0),(80,100,3),(80,30,0)]:
                audio = work/"sample.wav"
                with wave.open(str(audio),"wb") as w:
                    w.setparams((1,2,16000,0,"NONE",""))
                    raw = [int(strength*math.sin(2*math.pi*hz*i/16000))
                           if 4800<=i%16000<6400 else 0 for i in range(48000)]
                    w.writeframes(struct.pack("<48000h", *raw))
                track = score.analyze(audio,work,length=3000)
                self.assertEqual(len(direction.evidence(work,track,"bass")),expected)


class Revision(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.track = dict(duration_ms=15000,source_start_ms=5000,source="a.wav",fps=24)
        self.plan = direct.read(ROOT/"demo/plan.json")
        self.plan["shots"][0]["events"][0]["id"] = "keep_ticket"
        self.original = self.work/"original.json"
        direct.save(self.original,self.plan)
        self.updated = copy.deepcopy(self.plan)
        self.options = SimpleNamespace(work=self.work,basis="manual",gap_ms=1400,limit=6,
                                      plan=self.work/"after.json",compare=self.original,pin=[2000])

    def run_review(self):
        direct.save(self.work/"score.json",self.track)
        direct.save(self.options.plan,self.updated)
        return direction.run(self.options)

    def test_substitute_action_at_same_time_does_not_pass(self):
        events = self.updated["shots"][0]["events"]
        events[0]["ms"] = 2500
        events.insert(0,dict(ms=2000,action="窗外亮光一闪。"))
        result = self.run_review()
        self.assertEqual(result["nearest_events"][0]["delta_ms"],0)
        change = result["revision"][0]
        self.assertEqual((change["status"],change["after"]["ms"]),("moved",2500))
        self.assertTrue(result["notes"])

    def test_compare_wording_deleted_unlabelled_and_duplicates(self):
        event = self.updated["shots"][0]["events"][0]
        event["action"] = "她轻轻捏住车票。"
        self.assertEqual(self.run_review()["revision"][0]["status"],"reworded")
        self.assertNotIn("keep_ticket",deliver.visual_prompt(self.track,self.updated))
        event.pop("id")
        self.assertEqual(self.run_review()["revision"][0]["status"],"missing")
        self.plan["shots"][0]["events"][0].pop("id")
        self.assertEqual(revision.compare(self.plan,self.updated,[2000])[0]["status"],"check_identity")
        for shot in self.updated["shots"]:
            shot["events"][0]["id"] = "reused"
        with self.assertRaisesRegex(ValueError,"唯一"):
            self.run_review()

    def test_camera_and_framing(self):
        shot = self.updated["shots"][0]
        shot["scene"] = "固定机位，正面胸像。"
        shot["events"][0]["action"] = "镜头缓缓推近，她的鞋尖点地。"
        self.assertEqual({w["code"] for w in self.run_review()["warnings"]},{"camera","framing"})
        shot["scene"] = "贴水侧拍，机位固定。"
        shot["events"][0]["action"] = "镜头轻推，水纹散开。"
        self.assertEqual([w["code"] for w in self.run_review()["warnings"]],["camera"])
        shot["scene"] = "正面胸像。"
        shot["events"][0]["action"] = "镜头拉远到全身，她的鞋尖点地。"
        self.assertFalse(self.run_review()["warnings"])
        shot["scene"] = "固定机位，远景。"
        shot["events"][0]["action"] = "她的睫毛颤动。"
        self.assertEqual(self.run_review()["warnings"][0]["code"],"framing")

    def test_dense_breaks_and_shared_event(self):
        self.track["lrc"] = [dict(ms=t,text="短句") for t in (1900,2000,2250)]
        self.options.basis = "phrase"
        self.options.pin = []
        self.options.gap_ms = 100
        notes = self.run_review()["notes"]
        self.assertTrue(any("换行" in n for n in notes))
        self.assertTrue(any("共用" in n for n in notes))
