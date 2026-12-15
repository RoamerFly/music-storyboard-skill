from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/music-storyboard/scripts"))
import direct
import motion
import motion_review
import score


class Motion(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.audio = self.root/"a.wav"
        # The review reads only the digest. Audio decoding belongs to analysis and delivery.
        self.audio.write_bytes(b"source")
        self.track = dict(source_start_ms=0,duration_ms=4000,fps=24,source="a.wav",
                          source_sha256=score.source_digest(self.audio))
        self.plan = dict(title="试验",arc="出发",lock="圆手。",shots=[
            dict(name="准备",start=0,why="起句",scene="中景。",ending="她低头。",
                 events=[dict(id="turn",ms=500,action="她转身，跳起，落地。")])])
        self.fix = dict(shot=1,event=1,field="action",before="她转身，跳起，落地。",after="双脚落地。")
        self.planfile = self.root/"p.json"
        self.edits = self.root/"e.json"
        direct.save(self.root/"score.json",self.track)
        direct.save(self.planfile,self.plan)
        direct.save(self.edits,[self.fix])

    def test_kinds_and_evidence(self):
        for text,kind in [("镜头匀速推进。","sustained"),("她挥手，同时裙摆轻摆。","parallel"),
                          ("她回头。","single"),("她转身，再跳起。","sequence")]:
            with self.subTest(text=text):
                r = motion.classify(text,50,600)
                self.assertEqual(r["kind"],kind)
                self.assertEqual(bool(r["issues"]),kind=="sequence")
        self.assertEqual(motion.classify("她转身，再跳起。",0,0)["kind"],"first_frame")
        self.assertFalse(motion.classify("她转身，再跳起。",0,3900)["issues"])
        self.assertTrue(motion.classify("眨眼，双唇收窄，随即微拢。",0,430)["issues"])
        self.assertTrue(motion.classify("她转身，同时跳起、挥手。",0,800)["issues"])
        self.assertFalse(motion.classify("双唇轻合。",0,250)["issues"])

    def test_conflict_and_custom_constraints(self):
        self.assertEqual(motion.classify("她捏起纸角。",0,2000,"圆手。")["issues"][0]["code"],"anatomy")
        self.assertFalse(motion.classify("她捏起纸角。",0,2000,"手部近景。")["issues"])
        self.assertTrue(motion.classify("她转圈。",0,2000,"",["转圈"])["issues"])
        with self.assertRaises(ValueError):
            motion.review(dict(self.plan,avoid_actions="转圈"),[])

    def test_review_withholds_candidate(self):
        out = self.root/"review"
        report = motion_review.run(self.audio,self.root,self.planfile,out)
        self.assertEqual(report["status"],"revise")
        self.assertEqual(report["warnings"][0]["text"],self.fix["before"])
        self.assertEqual(report["warnings"][0]["start_ms"],0)
        self.assertEqual([p.name for p in out.iterdir()],["review.json"])
        with self.assertRaisesRegex(ValueError,"新"):
            motion_review.run(self.audio,self.root,self.planfile,out)

    def test_export_only_after_valid_edits(self):
        output = self.root/"revised"
        report = motion_review.run(self.audio,self.root,self.planfile,output,self.edits)
        self.assertEqual(report["actions"],1)
        self.assertFalse(report["warnings"])
        self.assertTrue(report["original_warnings"])
        event = direct.read(output/"candidate.json")["shots"][0]["events"][0]
        self.assertEqual(event,dict(ms=500,id="turn",action="双脚落地。"))
        text = (output/"视频提示词.txt").read_text(encoding="utf8")
        self.assertIn("0–0.5 秒",text)
        self.assertNotIn("转身",text)
        self.assertNotIn("sequence",text)
        self.assertEqual(direct.read(self.planfile),self.plan)
        direct.save(self.root/"limits.json",dict(max_chars=3))
        with self.assertRaises(ValueError):
            motion_review.run(self.audio,self.root,self.planfile,self.root/"bad",self.edits,self.root/"limits.json")
        self.assertFalse((self.root/"bad").exists())
        self.audio.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"摘要"):
            motion_review.run(self.audio,self.root,self.planfile,self.root/"bad")

    def test_stale_or_untrusted_edit(self):
        before = deepcopy(self.plan)
        for item in [dict(before="旧稿"),dict(ms=400),dict(shot=0),dict(after="随着音乐。"),
                     dict(event=True),dict(field="start"),dict(section=2)]:
            with self.subTest(item=item),self.assertRaises(ValueError):
                motion_review.revise(self.plan,[dict(self.fix,**item)])
        with self.assertRaisesRegex(ValueError,"重复"):
            motion_review.revise(self.plan,[self.fix,self.fix])
        self.assertEqual(before,self.plan)

    def test_full_song_times_and_inheritance(self):
        plan = dict(title="灯",arc="归来",lock="全景。",avoid_actions=["捏起"],
                    sections=[dict(name="开头",start=0,shots=[dict(self.plan["shots"][0],
                      events=[dict(ms=400,action="她挥手。")])]),
                      dict(name="后段",start=2000,shots=[dict(self.plan["shots"][0],
                      events=[dict(ms=500,action="她捏起花瓣。")])])])
        direct.save(self.planfile,plan)
        direct.save(self.root/"full-score.json",self.track)
        direct.save(self.edits,[dict(self.fix,section=2,before="她捏起花瓣。",after="她托起花瓣。")])
        r = motion_review.run(self.audio,self.root,self.planfile,self.root/"out",self.edits)
        self.assertEqual(r["status"],"review")
        self.assertEqual(r["original_warnings"][0]["source_ms"],2500)
        self.assertEqual(r["motion"][-2]["source_end_ms"],2500)
        self.assertEqual(len(r["parts"]),2)
