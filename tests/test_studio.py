"""Offline end-to-end storyboard tests with temporary synthetic media."""
from pathlib import Path
import importlib.util
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/music-storyboard/scripts"))
import direct
import direction
import mix_video
import mv_reference
import returns
import story_cast
import studio

ANALYSIS = all(importlib.util.find_spec(x) for x in ("numpy","PIL"))


class Studio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.b = Path(cls.temp.name)
        cls.video = cls.b/"测试.mp4"
        mix_video.ff("-f","lavfi","-i","color=black:s=160x90:r=24:d=3",
            "-f","lavfi","-i","sine=frequency=330:duration=3",
            "-vf","drawbox=w=iw:h=ih:color=white:t=fill:enable='gte(t,1)'",
            "-c:v","libx264","-c:a","aac",cls.video)
        cls.src = cls.b/"job.json"
        cls.cast = dict(lead="甲",people=[
            dict(id="甲",look="短圆手",can=["托住"]),
            dict(id="乙",look="围巾",can=["分指"])],
            relationships=[{"from":"乙","to":"甲","relation":"亲人"}])
        studio.save(cls.b/"cast.json",cls.cast)
        cls.spec = dict(mode="music",audio=cls.video.name,brief="托起茶杯",
                        duration_ms=2000,cast="cast.json")
        studio.save(cls.src,cls.spec)
        cls.work = studio.init(cls.src,cls.b/"music")
        cls.script = cls.b/"plan.json"
        cls.plan = dict(title="杯子",lock="室内",arc="喝茶",shots=[
            dict(start=0,name="茶",scene="甲在桌前",why="落点",
                 events=[dict(ms=500,actor="auto",action="{actor}伸手",requires=["分指"])])])
        studio.save(cls.script,cls.plan)
        cls.pack = story_cast.compile_story(cls.work,cls.script,cls.b/"pack","3000,5000")

    def test_mode_boundaries(self):
        for x in [dict(mode="adapt"),dict(mode="match"),dict(mode="montage",footage=[]),
                  dict(mode="music",footage=[self.video.name]),dict(fps=False),
                  dict(mode="montage",footage=[self.video.name]*2),dict(brief=" ")]:
            studio.save(self.b/"bad.json",dict(self.spec,**x))
            with self.assertRaises(ValueError):
                studio.init(self.b/"bad.json",self.b/"bad")
        self.assertFalse((self.b/"bad").exists())

    def test_protect_analysis_and_return_duration(self):
        with self.assertRaises(ValueError):
            studio.init(self.src,self.work)
        with self.assertRaisesRegex(ValueError,"第 1 镜"):
            story_cast.compile_story(self.work,self.script,self.b/"small","1500")
        doc = direct.read(self.pack/"takes.json")
        self.assertEqual(doc["takes"][0]["generate_ms"],3000)
        self.assertEqual(doc["takes"][0]["end_frame"],48)
        self.assertEqual(doc["assignments"][0]["actor"],"乙")
        self.assertNotIn("音乐",(self.pack/"视频提示词.txt").read_text(encoding="utf8"))

    def test_cast_respects_actor(self):
        e = dict(actor="甲",requires=["分指"],action="{actor}抓住",alternatives=[
            dict(requires=["托住"],action="{actor}托住木碗")])
        self.assertEqual(story_cast.cast_event(e,self.cast,True)["action"],"甲托住木碗")
        with self.assertRaises(ValueError):
            story_cast.cast_event(e,self.cast)
        e["alternatives"][0]["action"]="{actor}听到音乐"
        with self.assertRaises(ValueError):
            story_cast.cast_event(e,self.cast,True)
        e.update(actor="auto",requires=["转圈"],alternatives=[
            dict(actor="乙",action="{actor}向前一步")])
        self.assertEqual(story_cast.cast_event(e,self.cast,True)["actor"],"乙")
        e=dict(action="{actor}向前一步",relation="亲人")
        self.assertEqual(story_cast.cast_event(e,self.cast)["actor"],"乙")
        with self.assertRaises(ValueError):
            story_cast.cast_event(dict(e,relation="同事"),self.cast)

    def test_anatomy_is_scoped_to_performer(self):
        job,track=studio.load(self.work)
        plan=direct.read(self.script)
        action=plan["shots"][0]["events"][0]
        action.update(action="{actor}朝桌前镜头竖起食指。",requires=[])
        for actor,conflict in [("甲",True),("乙",False)]:
            action["actor"]=actor
            resolved,_=story_cast.resolve(job,plan,None)
            report=direction.audit(resolved,direct.compile_plan(track,resolved))
            codes=[n["code"] for n in report["warnings"]]
            self.assertEqual("anatomy" in codes,conflict)
            self.assertNotIn("reference",codes)
        self.assertTrue(direction.DEPENDENCY.search("承接前一镜头"))

    @unittest.skipUnless(ANALYSIS,"reference dependencies")
    def test_mv_cuts_and_lock(self):
        spec=dict(mode="match",reference=self.video.name,brief="照着镜头动作",duration_ms=2000)
        studio.save(self.b/"match.json",spec)
        w=studio.init(self.b/"match.json",self.b/"ref")
        index=direct.read(w/"index.json")
        self.assertEqual(index["cut_frames"],[24])
        obs=direct.read(w/"observations.json")
        for r in obs:
            r.update(action="起身",camera="定机位",direction="面向左")
        doc=dict(title="起身",arc="向前",lock="清晨",observations=obs)
        path=self.b/"obs.json"
        studio.save(path,doc)
        pack=story_cast.compile_story(w,path,self.b/"ref-out","2000")
        self.assertEqual([t["start_frame"] for t in direct.read(pack/"takes.json")["takes"]],[0,24])
        obs[0]["beat_frame"]=24
        studio.save(path,doc)
        with self.assertRaisesRegex(ValueError,"越界"):
            story_cast.compile_story(w,path,self.b/"wrong")
        obs[0]["beat_frame"]=23
        obs.reverse()
        studio.save(path,doc)
        with self.assertRaisesRegex(ValueError,"顺序"):
            story_cast.compile_story(w,path,self.b/"wrong")
        self.assertTrue(all((w/"frames"/k).exists() for s in index["shots"] for k in s["keys"]))
        dup=self.b/"dupes"
        dup.mkdir()
        for name in ("001.mp4","002.mp4"):
            shutil.copyfile(self.video,dup/name)
        with self.assertRaisesRegex(ValueError,"failures"):
            returns.assemble(w,pack,dup,self.b/"deny")
        self.assertIn("副本",direct.read(self.b/"deny-review/failures.json")[0]["reason"])

    @unittest.skipUnless(ANALYSIS,"reference dependencies")
    def test_camera_inference(self):
        import numpy as np
        a=np.random.default_rng(31).integers(0,255,(49,112),dtype=np.int16)
        field=mv_reference.movement([a,np.roll(a,-3,axis=1)],0,2,10)
        self.assertEqual(field["dx"],-3)
        self.assertGreater(field["agreement"],.7)
        self.assertEqual(mv_reference.boundaries([1,4,38,4,2,1]),[3])

    def test_detect_align_remeasure(self):
        folder=self.b/"aligned"
        folder.mkdir()
        shutil.copyfile(self.video,folder/"001.mp4")
        opts=dict(detect=dict(roi=[0,0,1,1],edge="enter",threshold=.6,
            rgb=[[230]*3,[255]*3]))
        studio.save(folder/"offsets.json",{"001.mp4":opts})
        out=returns.assemble(self.work,self.pack,folder,self.b/"film","160x90",editor=True)
        report=direct.read(out/"timeline.json")
        self.assertEqual(report["shots"][0]["in_ms"],500)
        self.assertEqual(report["events"][0]["status"],"matched")
        self.assertEqual(report["events"][0]["output_frame"],12)
        self.assertTrue((out/"时间线.html").is_file())
        self.assertEqual(report["warnings"],[])

    def test_errors_are_actionable(self):
        folder=self.b/"bad-takes"
        folder.mkdir()
        for opts in (None,dict(observed_ms=100),dict(in_ms=1500),dict(sha256="wrong")):
            if opts:
                if not (folder/"001.mp4").exists():
                    shutil.copyfile(self.video,folder/"001.mp4")
                studio.save(folder/"offsets.json",{"001.mp4":opts})
            with self.assertRaisesRegex(ValueError,"failures"):
                returns.assemble(self.work,self.pack,folder,self.b/"fail")
        self.assertFalse((self.b/"fail").exists())
        self.assertEqual(len(list(self.b.glob("fail-review*/failures.json"))),4)

    def test_mix_and_review(self):
        second=self.b/"alt.mp4"
        mix_video.ff("-i",self.video,"-vf","hflip","-an",second)
        p=self.b/"mix.json"
        studio.save(p,dict(self.spec,mode="montage",footage=[self.video.name,second.name]))
        w=studio.init(p,self.b/"montage")
        out=studio.mix(w,self.b/"edit",["--cuts","1000","--plan-only"])
        self.assertEqual(len(direct.read(out/"timeline.json")["shots"]),2)
        with self.assertRaises(ValueError):
            studio.mix(w,self.b/"extra",["--start","300"])
        another=story_cast.compile_story(self.work,self.script,self.b/"another")
        rep=returns.review(self.work,[self.pack,another],self.b/"review.json")
        self.assertTrue(direct.read(rep)["pairs"][0]["check_reuse"])
        studio.save(p,dict(self.spec,start_ms=500))
        other=studio.init(p,self.b/"another-start")
        with self.assertRaisesRegex(ValueError,"音源或选段"):
            returns.review(other,[self.pack,another],self.b/"reject.json")

    @unittest.skipUnless(importlib.util.find_spec("pyJianYingDraft"),"optional editor")
    def test_video_as_draft_audio(self):
        second=self.b/"silent.mp4"
        mix_video.ff("-i",self.video,"-an",second)
        spec=self.b/"av.json"
        studio.save(spec,dict(self.spec,mode="montage",start_ms=300,footage=[self.video.name,second.name]))
        w=studio.init(spec,self.b/"av")
        out=studio.mix(w,self.b/"draft",["--cuts","1000","--size","160x90","--draft"])
        doc=direct.read(out/"剪映草稿/draft_content.json")
        self.assertEqual(Path(doc["materials"]["audios"][0]["path"]),out/"草稿配乐.wav")
        self.assertTrue((out/"草稿配乐.wav").is_file())
        track=next(t for t in doc["tracks"] if t["type"]=="audio")
        self.assertEqual(track["segments"][0]["source_timerange"]["start"],0)

if __name__=="__main__":
    unittest.main()
