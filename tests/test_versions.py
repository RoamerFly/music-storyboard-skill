import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/music-storyboard/scripts"))
import direct
import line_review
import score
import song_context
import versions


class Lines(unittest.TestCase):
    def test_joins_splits_and_gaps(self):
        rows = [(100,900,"风吹"),(1000,1900,"山岗"),(2000,4700,"走过街口")]
        report = line_review.compare(rows, ["风吹，山岗","走过","街口"], 5000)
        self.assertTrue(report["same_text"])
        a,b,c = report["reference_lines"]
        self.assertEqual((a["start_ms"],a["internal_starts_ms"],a["end_ms"]),(100,[1000],1900))
        self.assertEqual(b["listen_ms"],[2000,4700])
        self.assertIsNone(b["end_ms"])
        self.assertIsNone(c["start_ms"])
        self.assertEqual(c["end_ms"],4700)

    def test_missing_extra_and_repeated(self):
        rows = [(250,850,"归来"),(2000,2600,"回家")]
        r = line_review.compare(rows, ["归来","等候","回家"],3000)
        self.assertFalse(r["same_text"])
        self.assertEqual(r["differences"][0]["kind"],"missing")
        self.assertEqual(r["differences"][0]["listen_ms"],[350,2500])
        self.assertEqual(r["reference_lines"][1]["status"],"check_text")
        self.assertEqual(r["reference_lines"][2]["start_ms"],2000)
        r = line_review.compare(rows, ["归来","归来","回家"],3000)
        for item in r["reference_lines"][:2]:
            self.assertEqual(item["status"],"ambiguous_repeat")
            self.assertIsNone(item["start_ms"])
        self.assertEqual(line_review.compare(rows,["回家"],3000)["differences"][0]["kind"],"extra")
        self.assertEqual(line_review.compare([],["回家"],3000)["differences"][0]["listen_ms"],[0,3000])
        with self.assertRaises(ValueError):
            line_review.compare(rows,["。"],3000)

    def test_multilingual_groups_and_repeat(self):
        groups = [(0,"清晨微雨"),(0,"译文"),(300,"拂过"),(450,"小路"),
                  (900,"清晨微雨拂过小路"),(1200,"清晨"),(1300,"微雨"),(1400,"拂过小路")]
        rows = [(0,300,"清晨微雨"),(300,600,"拂过小路")]
        report = song_context.neighbors([dict(ms=t,text=x) for t,x in groups],0,600,rows)
        self.assertEqual([h["start_ms"] for h in report["regrouped_matches"]],[0,900,1200])
        self.assertEqual(line_review.occurrences({0:["清晨微雨","拂过小路"]},["清晨微雨拂过小路"]),[])
        self.assertFalse(line_review.occurrences({0:["春天"]},["春天"]))

    def test_full_context_and_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            track = dict(source_start_ms=0,duration_ms=9000,source="test.wav",source_sha256="ff")
            direct.save(root/"full-score.json",track)
            direct.save(root/"lyrics-review.json",dict(track,status="official", reference_text="旧版分行",
                                                      cues=[dict(ms=100,text="雨中你向我走来")]))
            ref = root/"ref.txt"
            ref.write_text("雨中\n你向我走来",encoding="utf8")
            report = line_review.review(root,ref,full=True)
            self.assertTrue(report["same_text"])
            self.assertEqual(report["lyrics_status"],"unverified")
            self.assertIsNone(report["reference_lines"][1]["start_ms"])
            with self.assertRaisesRegex(ValueError,"目标录音"):
                versions.crosscheck([],track,root,root,"wrong")


@unittest.skipUnless(importlib.util.find_spec("numpy"),"optional NumPy")
class Versions(unittest.TestCase):
    def test_tempo_pitch_and_unknown(self):
        import numpy as np
        ref = np.repeat(np.eye(12)[np.random.default_rng(88).integers(0,12,24)],5,axis=0)
        target = np.vstack((np.zeros((12,12)),np.roll(versions.stretch(ref,132),-3,axis=1)))
        hit, = versions.search(ref,target,6000,7200)
        self.assertEqual((hit["start_ms"],hit["end_ms"],hit["semitones"]),(600,7200,-3))
        self.assertEqual(versions.search(ref,ref,6000,6000,0),[])
        self.assertEqual(versions.search(ref,np.zeros_like(ref),6000,6000),[])
        self.assertEqual(versions.search(np.zeros_like(ref),ref,6000,6000),[])
        with self.assertRaisesRegex(ValueError,"4 秒"):
            versions.search(ref[:70],ref,3500,6000)

    def test_partial_and_repeated(self):
        import numpy as np
        ref = np.eye(12)[np.random.default_rng(75).integers(0,12,120)]
        partial = ref.copy()
        partial[-40:] = 0
        self.assertFalse(versions.search(ref,partial,6000,6000))
        target = np.vstack([ref]*5)
        hits = versions.search(ref,target,6000,30000,6000)
        self.assertEqual(len(hits),3)
        self.assertTrue(all(h["end_ms"]<=6000 or h["start_ms"]>=12000 for h in hits))
        ordered = sorted(hits,key=lambda h:h["start_ms"])
        self.assertTrue(all(a["end_ms"]<=b["start_ms"] for a,b in zip(ordered,ordered[1:])))

    def test_version_estimates_only(self):
        import numpy as np
        from benchmark_versions import encode, melody
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src, target = root/"a.wav",root/"b.wav"
            notes = [0,2,6,3,4,0,9,8,7,2,6,1,2,0,1]
            encode(src,melody(notes))
            encode(target,np.r_[np.zeros(8000),melody(notes,.9,2)])
            work, full = root/"source",root/"target"
            full.mkdir()
            track = score.analyze(src,work,length=6000)
            direct.save(work/"lyrics-review.json",dict(track,cues=[dict(ms=0,text="天光照在石桥上")]))
            info = dict(source=target.name,source_sha256=score.source_digest(target),
                        source_start_ms=0,duration_ms=6400)
            direct.save(full/"full-score.json",info)
            direct.save(full/"lyrics-review.json",dict(info,cues=[dict(ms=1000,text="天光照在"),
                                                                  dict(ms=4000,text="石桥上")]))
            plan = root/"plan.json"
            direct.save(plan,dict(title="桥",arc="清晨",lock="竖屏。",
                        shots=[dict(start=0,name="桥",scene="远景。",why="起句",
                                    events=[dict(ms=2000,action="云影越过石桥。")])]))
            before = {p:p.read_bytes() for p in root.rglob("*") if p.is_file()}
            report = versions.compare(src,work,target,plan,full)
            hit, = report["candidates"]
            self.assertEqual(report["status"],"review")
            self.assertEqual(hit["lyrics"],"same_text")
            self.assertEqual(hit["review_actions"][0]["estimated_target_ms"],2800)
            self.assertEqual(before,{p:p.read_bytes() for p in root.rglob("*") if p.is_file()})
            direct.save(full/"lyrics-review.json",dict(info,cues=[dict(ms=1000,text="桥下芦苇随风动")]))
            mismatch = versions.compare(src,work,target,plan,full)
            self.assertEqual(mismatch["status"],"no_text_match")
            hit, = mismatch["candidates"]
            self.assertEqual(hit["lyrics"],"check_difference")
            self.assertNotIn("review_actions",hit)
            (full/"lyrics-review.json").unlink()
            hit, = versions.compare(src,work,target,plan,full)["candidates"]
            self.assertEqual(hit["lyrics"],"unknown")
            self.assertNotIn("review_actions",hit)
            src.write_bytes(b"replaced")
            with self.assertRaisesRegex(ValueError,"摘要"):
                versions.compare(src,work,target)
