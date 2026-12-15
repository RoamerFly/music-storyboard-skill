import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"skills/music-storyboard/scripts"))
import concepts
import deliver
import direct
import score
import song_context


class Context(unittest.TestCase):
    def test_clip_relative_and_source_coordinates(self):
        rows=[(100,400,"春风"),(400,700,"掠过河岸")]
        lines=[dict(ms=t,text=s) for t,s in [(0,"前文"),(100,"春风"),(400,"掠过河岸"),
               (950,"上一句"),(1100,"春风"),(1100,"另行译文"),(1400,"掠过河岸。"),(1800,"下一句")]]
        r=song_context.neighbors(lines,1000,800,rows)
        self.assertEqual(r["matching_line_starts_ms"],[100,1100])
        self.assertEqual(r["in_clip_groups"],2)
        self.assertEqual(r["before"][-1]["clip_ms"],-50)
        self.assertEqual(r["after"][0]["clip_ms"],800)
        self.assertEqual(r["after"][0]["source_ms"],1800)

    def test_missing_and_fragmentary_input(self):
        self.assertFalse(song_context.neighbors([],100,1000,[])["matching_line_starts_ms"])
        self.assertFalse(song_context.similar([4.]*130,0,4000))
        self.assertFalse(song_context.similar([1,4]*60,0,2000))
        with self.assertRaisesRegex(ValueError,"超出"):
            song_context.overview([0]*60,6000,4000,3000)

    def test_audio_only_does_not_consume_lyrics(self):
        with tempfile.TemporaryDirectory() as d:
            work=Path(d)
            audio=work/"local.wav"
            with wave.open(str(audio),"wb") as f:
                f.setparams((1,2,16000,0,"NONE",""))
                f.writeframes(bytes(16000*2*11))
            score.analyze(audio,work,start=4000,length=6000)
            (work/"lyrics-review.json").write_text("not valid json",encoding="utf8")
            r=song_context.analyze(audio,work,rhythm_only=True)
            self.assertIsNone(r["lyrics"])
            self.assertEqual(len(r["windows"]),2)
            self.assertEqual(r["windows"][-1]["end_ms"],11000)
            self.assertEqual(r["similar_envelopes"],[])
            audio.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"摘要"):
                song_context.analyze(audio,work)

    def test_non_overlapping_envelopes(self):
        ref=[int((x*7)%19)*40 for x in range(50)]
        r=song_context.overview(ref+[0]*20+ref,12000,0,5000)
        self.assertEqual(r["similar_envelopes"][0]["source_ms"],7000)
        self.assertIsNone(r["around_clip"]["before"])
        self.assertEqual(r["around_clip"]["after"]["end_ms"],10000)

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"optional NumPy")
    def test_pitch_class_reprise(self):
        import numpy as np
        motif = list(np.eye(12)[np.random.default_rng(14).integers(0,12,50)])
        r=song_context.melodic_candidates(motif+[np.zeros(12)]*20+motif,0,5000)
        self.assertEqual(r,[dict(source_ms=7000,similarity=1.)])
        self.assertEqual(song_context.melodic_candidates([np.zeros(12)]*150,0,5000),[])


class Concepts(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work=Path(tmp.name)
        self.track=dict(source="a.wav",duration_ms=15000,fps=24,source_start_ms=35000,
                        lrc=[dict(ms=1000,text="测试短句"),dict(ms=4900,text="另外一句")])
        direct.save(self.work/"score.json",self.track)
        self.plan=direct.read(ROOT/"demo/plan.json")
        self.plan["shots"][0]["events"][0]["id"]="ticket"
        self.plan["shots"][1]["events"][0]["id"]="step"
        self.plan["concept"]=dict(motif="内部说明",risk="不要写入成品",links=[
            dict(id="ticket",cue=1,meaning="犹豫"),dict(id="step",cue=2,meaning="迈步")])
        self.a,self.b=self.work/"a.json",self.work/"b.json"
        direct.save(self.a,self.plan)

    def compare(self,**kwargs):
        direct.save(self.b,self.plan)
        return concepts.compare(self.work,[self.a,self.b],**kwargs)

    def test_same_actions_even_when_titled_differently(self):
        self.plan["title"]="另一部作品"
        report=self.compare(pins=[2000])
        self.assertTrue(report["pairs"][0]["check_reuse"])
        row=report["plans"][1]
        self.assertEqual(row["status"],"review")
        self.assertEqual(row["concept"]["links"][1]["offset_from_start_ms"],100)
        self.assertNotIn("内部说明",deliver.visual_prompt(self.track,self.plan))
        self.assertNotIn("不要写入成品",deliver.visual_prompt(self.track,self.plan))

    def test_broken_plan_isolated_and_silent_guard(self):
        self.plan["shots"][1]["ending"]="跟随鼓点转身。"
        r=self.compare(rhythm_only=True)
        self.assertEqual([p["status"] for p in r["plans"]],["review","invalid"])
        self.assertNotIn("concept",r["plans"][0])
        self.assertFalse(r["pairs"])

    def test_missing_event_wrong_cue_and_invalid_order(self):
        links=self.plan["concept"]["links"]
        for field,value in [("id","no_such_event"),("cue",3),("cue",True),("id","ticket")]:
            old=links[1][field]
            links[1][field]=value
            self.assertEqual(self.compare()["plans"][1]["status"],"invalid")
            links[1][field]=old
        links.reverse()
        self.assertEqual(self.compare()["plans"][1]["status"],"invalid")

    def test_missing_pin_and_repeated_actions(self):
        e=self.plan["shots"][1]["events"][1]
        e["action"]=self.plan["shots"][1]["events"][0]["action"]
        r=self.compare(pins=[8001])
        self.assertEqual(r["plans"][1]["missing_ms"],[8001])
        self.assertEqual(r["plans"][1]["status"],"revise")
        self.assertTrue(any(w["code"]=="repeat" for w in r["plans"][1]["warnings"]))
        self.assertEqual(self.compare(profile={"max_chars":5})["plans"][0]["status"],"invalid")
