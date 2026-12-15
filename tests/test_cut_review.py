import csv
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/music-storyboard/scripts"))
import cut_review
import direct
import score


class Cuts(unittest.TestCase):
    def setUp(self):
        self.track = dict(duration_ms=15000,source_start_ms=25000,fps=24)
        self.plan = dict(title="归途",arc="进站",lock="9:16 竖屏。",reference_images=0,shots=[])
        for n in range(3):
            t = n*5000
            self.plan["shots"].append(dict(name="进站",start=t,scene="画左站着一个人。",why="起句",
                                           events=[dict(ms=t+1550,action="他转头。"),
                                                   dict(ms=t+3800,action="他把包背好。")],
                                           ending="他站定。"))
        self.join = dict(at_ms=5000,ending="他双手握住背带。",view="近景。",pose="双手握背带。",
                         gaze="眼睛看向右边。",prop="蓝色背包。",motion="头发向右飘。")

    def inspect(self, **kwargs):
        return cut_review.inspect(self.track,self.plan,kwargs.pop("profile",{}),[5000,10000],**kwargs)

    def test_multiple_lengths_and_visual_only_join(self):
        before = deepcopy(self.plan)
        draft,report,files = self.inspect(joins=[self.join],profile=dict(max_clip_ms=10000))
        self.assertEqual(before,self.plan)
        self.assertNotEqual(self.plan,draft)
        self.assertEqual([p["ms"] for p in report["actions"]],[1550,3800,6550,8800,11550,13800])
        self.assertEqual(report["actions"][-1]["source_ms"],38800)
        self.assertTrue(all(p["delta_ms"]==0 for p in report["actions"]))
        self.assertEqual(len(files["fixed-5000"]),3)
        self.assertEqual(len(files["elastic"]),2)
        self.assertIn("握住背带",files["fixed-5000"]["视频提示词-01.txt"])
        self.assertIn("眼睛看向右边",files["fixed-5000"]["视频提示词-02.txt"])
        self.assertNotIn("fixed-10000",files)
        self.assertEqual(report["variants"]["fixed-10000"]["missing_ms"],5000)

    def test_shift_with_reserve(self):
        a,b,_ = self.plan["shots"]
        a["min_hold_ms"] = 400
        b.update(start=5300,min_prep_ms=800)
        _,report,_ = self.inspect()
        cut = report["variants"]["fixed-5000"]["cuts"][0]
        self.assertEqual(cut["kind"],"ending")
        self.assertEqual(cut["movable_from_ms"],[5300])
        w = report["boundaries"][0]
        self.assertEqual((w["earliest_ms"],w["latest_ms"]),(4200,5750))
        draft,r,files = self.inspect(joins=[dict(at_ms=5300,move_to_ms=5000)])
        self.assertEqual(draft["shots"][1]["start"],5000)
        self.assertEqual(r["variants"]["fixed-5000"]["original_conflicts"],1)
        self.assertIn("fixed-5000",files)
        with self.assertRaisesRegex(ValueError,"可用范围"):
            self.inspect(joins=[dict(at_ms=5300,move_to_ms=5751)])

    def test_mid_action_and_landing(self):
        b = self.plan["shots"][1]
        b.update(start=4400)
        _,r,_ = self.inspect()
        cut = r["variants"]["fixed-5000"]["cuts"][0]
        self.assertEqual((cut["kind"],cut["interval_ms"]),("action",[4400,6550]))
        b["events"][0]["ms"] = 5000
        _,r,_ = self.inspect()
        self.assertEqual(r["variants"]["fixed-5000"]["cuts"][0]["kind"],"landing")

    def test_short_tail(self):
        _,report,files = self.inspect(tail_hold="保持站姿。")
        item = report["variants"]["fixed-10000"]
        self.assertEqual(item["status"],"trim_required")
        self.assertEqual([p["end_ms"] for p in item["parts"]],[10000,15000])
        self.assertEqual(item["parts"][-1]["trim_ms"],5000)
        text = files["fixed-10000"]["视频提示词-02.txt"]
        self.assertIn("5–10 秒　保持站姿。",text)
        self.assertEqual(item["parts"][-1]["chars"],len(text))
        self.assertEqual(text.count("他转头"),1)
        self.assertTrue(text.startswith("10 秒。"))

    def test_full_and_locked_sections(self):
        plan = self.plan
        shots = plan.pop("shots")
        plan["sections"] = [dict(start=0,name="上",shots=shots[:2]),dict(start=10000,name="下",shots=shots[2:])]
        shots[2]["start"] = 0
        for e in shots[2]["events"]:
            e["ms"] -= 10000
        self.track.update(source_start_ms=0)
        with self.assertRaisesRegex(ValueError,"可用范围"):
            self.inspect(joins=[dict(at_ms=10000,move_to_ms=9900)])
        _,report,outputs = self.inspect(profile=dict(max_shots=1),pad_to=10000,tail_hold="保持站姿。")
        self.assertNotIn("fixed-10000",outputs)
        self.assertEqual(report["actions"][-1]["source_ms"],13800)
        variant = report["variants"]["trim-10000"]
        self.assertEqual(variant["trim_total_ms"],15000)
        self.assertEqual([p["keep_ms"] for p in variant["parts"]],[5000]*3)
        self.assertEqual(len(outputs["trim-10000"]),3)

    def test_limits_and_rejected_joins(self):
        for join in (dict(self.join,prop="听见音乐。"),dict(self.join,prop=""),
                     dict(at_ms=0,move_to_ms=1),dict(at_ms=6000)):
            with self.subTest(join=join), self.assertRaises(ValueError):
                self.inspect(joins=[join])
        with self.assertRaises(ValueError):
            self.inspect(joins=[self.join,self.join])
        for hold in ("伴奏。","延续上一镜头。","保持3秒。","参照参考图。","云"*300):
            _,r,out = self.inspect(profile=dict(max_images=0,max_chars=260),tail_hold=hold,pad_to=10000)
            self.assertNotIn("fixed-10000",out)
            self.assertNotIn("trim-10000",out)
        with self.assertRaisesRegex(ValueError,"allowed_ms"):
            self.inspect(profile=dict(allowed_ms=[5000]))
        _,r,out = self.inspect(profile=dict(max_clip_ms=5000),tail_hold="保持站姿。",pad_to=10000)
        self.assertNotIn("trim-10000",out)
        self.assertNotIn("fixed-10000",out)

    def test_export_and_guard_original(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            path,plan,target = work/"audio.wav",work/"plan.json",work/"check"
            with wave.open(str(path),"wb") as f:
                f.setparams((1,2,8000,0,"NONE",""))
                f.writeframes(bytes(16000*15))
            score.analyze(path,work,length=15000)
            direct.save(plan,self.plan)
            cut_review.run(path,work,plan,target,tail_hold="保持站姿。",player=True)
            folder = target/"fixed-10000"
            self.assertTrue((folder/"分镜试听.html").is_file())
            with wave.open(str(folder/"配乐.wav")) as f:
                self.assertEqual(f.getnframes(),120000)
            with (folder/"裁尾时间表.csv").open(encoding="utf-8-sig") as f:
                self.assertEqual(list(csv.reader(f))[-1][3:6],["10000","5000","5000"])
            with self.assertRaisesRegex(ValueError,"新"):
                cut_review.run(path,work,plan,target)
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"摘要"):
                cut_review.run(path,work,plan,work/"other")
