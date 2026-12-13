"""Local-only regression cases. All video fixtures are generated in temporary folders."""
from argparse import Namespace
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/music-storyboard/scripts"))
import articulation
import comfy_local
import continuity
import edit_project
import medley
import mix_plan
import mix_video
import vocal_review


class Local(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.base = Path(td.name)

    def test_medley_rebase_and_samples(self):
        plan = self.base/"parts.json"
        path = self.base/"tone.wav"
        mix_video.ff("-f","lavfi","-i","sine=frequency=440:duration=2",path)
        sub = self.base/"line.srt"
        sub.write_text("1\n00:00:00,000 --> 00:00:02,000\n测试\n",encoding="utf8")
        item = dict(audio=path.name,srt=sub.name,length_ms=1400,start_ms=200)
        parts = [item,dict(item,fade_ms=300),item]
        plan.write_text(json.dumps(parts))
        dest = medley.join(plan,self.base/"edit")
        with wave.open(str(dest/"串烧.wav"),"rb") as f:
            self.assertEqual(f.getnframes(),3900*48)
        self.assertEqual([(a,b) for a,b,_ in medley.srt(dest/"歌词字幕.srt")],
                         [(0,1250),(1250,2500),(2500,3900)])
        parts[2] = dict(item,fade_ms=1200)
        plan.write_text(json.dumps(parts))
        with self.assertRaisesRegex(ValueError,"三曲"):
            medley.join(plan,self.base/"bad")

    def test_retime_boundaries(self):
        anchors = [dict(id=1,event_ms=500,ms=250),dict(id=1,event_ms=1250,ms=750)]
        self.assertEqual(mix_plan.schedule(0,24,24,anchors,{},True)[2:],((1,125.),1.5))
        for sync,enable in [({},False),({1:dict(offset_ms=0,ranges=[[0,24]])},True)]:
            with self.assertRaisesRegex(ValueError,"冲突"):
                mix_plan.schedule(0,24,24,anchors,sync,enable)
        with self.assertRaisesRegex(ValueError,"速度"):
            mix_plan.schedule(0,24,24,[anchors[0],dict(anchors[1],event_ms=1800)],{},True)

    def test_direction(self):
        before = bytes([20 if i%16==7 else 230 for i in range(224)])
        after = bytes([20 if i%16==8 else 230 for i in range(224)])
        self.assertEqual(continuity.velocity(before,after)[0],1)
        tracks = {1:[(1,0,3,112)],2:[(-1,0,3,122)]}
        self.assertTrue(continuity.seam(tracks,dict(id=1,out_ms=500),2,0)["review"])

    def test_editor_protects_anchors_and_source(self):
        source = self.base/"source"
        source.write_bytes(b"1")
        shot = dict(id=1,in_ms=500,out_ms=1500,role="story",anchors=[{}],end_frame=24,start_frame=0)
        def prepare(change):
            return edit_project.prepare([source],source,[shot.copy()],[],24,False,
                                        [(1,0,2000,[])],change,{})
        uid = prepare(None)["base"]
        edits = self.base/"changes.json"
        edits.write_text(json.dumps(dict(base=uid,offset_frames=[1])))
        with self.assertRaisesRegex(ValueError,"锁定"):
            prepare(edits)
        source.write_bytes(b"2")
        with self.assertRaisesRegex(ValueError,"不匹配"):
            prepare(edits)

    def test_comfy_resume_bounded_retry_and_guard(self):
        graph = self.base/"graph.json"
        graph.write_text('{"4":{"class_type":"SaveVideo","inputs":{}}}')
        with self.assertRaises(ValueError):
            comfy_local.checked({"1":dict(class_type="CloudNode",inputs={})})
        args = Namespace(root=self.base,graphs=[graph],work=self.base/"work",port=8188,
                         min_ms=500,min_motion=0,timeout=10,retry=1,index_fps=None)
        clip = self.base/"shot.mp4"
        mix_video.ff("-f","lavfi","-i","color=black:s=160x90:r=24:d=1",clip)
        self.assertEqual(comfy_local.assess(clip,500,.001),"low_motion")
        posts = []
        def local(port,endpoint,data=None):
            if endpoint=="prompt":
                posts.append(data["client_id"])
                return {"prompt_id":str(uuid.uuid4())}
            pid = endpoint.split("/")[-1]
            f = "wrong.mp4" if len(posts)==1 else clip.name
            return {pid:dict(status=dict(status_str="success"),outputs={"4":dict(
                images=[dict(filename=f,type="output")])})}
        with patch.object(comfy_local,"request",local):
            comfy_local.run(args)
            comfy_local.run(args)
        self.assertEqual(len(set(posts)),2)
        args.work = self.base/"uncertain"
        with patch.object(comfy_local,"request",side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                comfy_local.run(args)
            with self.assertRaisesRegex(ValueError,"禁止重复"):
                comfy_local.run(args)

    def test_dark_coverage_and_local_patch(self):
        self.assertIsNone(vocal_review.opening(bytes([40,68,79])*1600))
        clip = self.base/"clip.mp4"
        mix_video.ff("-f","lavfi","-i","testsrc2=s=160x90:r=24:d=1",clip)
        dest = self.base/"result.mp4"
        plan = dict(start_frame=10,end_frame=13,donor_offset=-3,roi=[.4,.4,.6,.6],
                    confirmed=True,video_sha256=articulation.source_digest(clip))
        with self.assertRaises(ValueError):
            articulation.patch(clip,dest,dict(plan,confirmed=False),24)
        articulation.patch(clip,dest,plan,24)
        self.assertEqual(mix_video.video_info(dest,1)["duration_ms"],1000)


if __name__=="__main__":
    unittest.main()
