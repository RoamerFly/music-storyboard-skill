import copy
import itertools
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import wave
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"skills/music-storyboard/scripts"))
import direction
import direct
import deliver
import score


class Direction(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.track = dict(duration_ms=15000, fps=24, source="example.wav", source_start_ms=7000)
        self.plan = direct.read(ROOT/"demo/plan.json")

    def test_strength_optimum_not_greedy(self):
        hits = [dict(ms=t, strength=s) for t,s in
                [(100,.71),(600,1.),(1100,.72),(1900,.25),(2400,.9),(4000,.25)]]
        for limit in range(1,6):
            chosen = direction.select(self.track,hits,"onset",gap_ms=800,limit=limit)
            optimum = max(sum(h["strength"] for h in group)
                          for n in range(limit+1) for group in itertools.combinations(hits,n)
                          if all(b["ms"]-a["ms"]>=800 for a,b in zip(group,group[1:])))
            self.assertAlmostEqual(sum(h["strength"] for h in chosen),optimum)
            self.assertTrue(all(b["ms"]-a["ms"]>=800 for a,b in zip(chosen,chosen[1:])))

    def test_manual_pins_and_no_invented_beats(self):
        self.assertEqual(direction.select(self.track, [], "onset"), [])
        selected = direction.select(self.track,[dict(ms=200,strength=1)],"bass",[250,280,280])
        self.assertEqual(selected,[dict(ms=t,basis="manual") for t in (250,280)])
        with self.assertRaises(ValueError):
            direction.select(self.track, [], "manual", [15000])
        with self.assertRaises(ValueError):
            direction.select(self.track, [], "manual", [10,12], limit=1)

    def test_real_bass_attacks_and_silence(self):
        source = self.work/"pulses.wav"
        for amplitude in (0,18000):
            with wave.open(str(source),"wb") as f:
                f.setparams((1,2,16000,0,"NONE",""))
                raw = [int(amplitude*math.sin(2*math.pi*80*i/16000))
                       if 4800 <= i%16000 < 6400 else 0 for i in range(48000)]
                f.writeframes(struct.pack("<48000h",*raw))
            track = score.analyze(source,self.work,length=3000)
            times = [h["ms"] for h in direction.evidence(self.work,track,"bass")]
            if not amplitude:
                self.assertEqual(times,[])
            else:
                self.assertEqual(len(times),3)
                self.assertTrue(all(abs(a-b)<=30 for a,b in zip(times,(300,1300,2300))))
        with self.assertRaisesRegex(ValueError,"不匹配"):
            direction.evidence(self.work,dict(track,onsets=[]),"bass")

    def test_clipped_line_and_manual_drift(self):
        self.track["lrc"]=[dict(ms=-300,end_ms=500,text="前句"),dict(ms=1000,text="第二行")]
        self.assertEqual(direction.evidence(self.work,self.track,"phrase"),[dict(ms=1000)])
        direct.save(self.work/"score.json",self.track)
        plan = self.work/"plan.json"
        direct.save(plan,self.plan)
        report = direction.run(SimpleNamespace(work=self.work, basis="manual", plan=plan,
                               gap_ms=1400, limit=4, pin=[1990,2000]))
        self.assertEqual([x["delta_ms"] for x in report["nearest_events"]],[10,0])
        self.assertEqual([x["code"] for x in report["warnings"]],["pin"])
        self.assertTrue(report["notes"])

    def test_action_and_continuity_advisories_do_not_leak(self):
        a,b,_ = self.plan["shots"]
        a["out_state"] = {"车票":"右手"}
        b["in_state"] = {"车票":"左手"}
        b["scene"] = "接上一镜，00:05 转为近景。"
        b["events"][:1] = [dict(ms=4100,action="转身，跳起，落地。"),
                            dict(ms=4101,action="沿用上段姿势。")]
        before = copy.deepcopy(self.plan)
        shots = direct.compile_plan(self.track,self.plan)
        warnings = direction.audit(self.plan,shots)["warnings"]
        self.assertEqual({r["code"] for r in warnings},
                         {"short","sequence","frame","time","reference","continuity"})
        self.assertTrue(all(r["shot"]==2 for r in warnings))
        self.assertEqual(self.plan,before)
        text = deliver.visual_prompt(self.track,self.plan)
        self.assertNotIn("左手",text)
        self.assertNotIn("continuity",text)

    def test_aspect_ratio_and_intentional_first_frame(self):
        for ratio in ("9:16","16:9","4:3"):
            plan = dict(self.plan,lock=ratio+" 站台上只有一位女孩。")
            shots = direct.compile_plan(self.track,plan)
            self.assertEqual(direction.audit(plan,shots)["warnings"],[])
