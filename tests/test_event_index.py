"""Exercise frame time bases, coverage and real decoded image changes."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/music-storyboard/scripts"))
import event_index
import mix_video
import semantic_events
import mix_plan
import visual_cues
import montage
from score import source_digest


class IndexTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_static_frame_coverage_and_detail(self):
        rows = event_index.select([(0,0)]*25,12,[(1000,1250),(1000,1100)])
        self.assertEqual([r["frame"] for r in rows],[0,12,13,14,24])
        self.assertFalse(any("change" in r["reason"] for r in rows))
        self.assertIn("detail",rows[1]["reason"])
        with self.assertRaises(ValueError):
            event_index.select([(0,0)]*25,12,[(900,4000)])

    def test_flash_cut_and_mixed_fps(self):
        clip = self.folder/"短片.mp4"
        mix_video.ff("-f","lavfi","-i","color=c=black:r=25:s=160x90:d=2,"
                     "drawbox=c=white:t=fill:enable='eq(n,10)+gte(n,30)'","-c:v","libx264",clip)
        dest = event_index.build([clip],self.folder/"index",30,["1:1000:1300"])
        info = json.loads((dest/"index.json").read_text(encoding="utf8"))["sources"][0]
        self.assertEqual(info["frame_count"],60)
        self.assertEqual([r["frame"] for r in info["frames"] if "change" in r["reason"]],[12,36])
        self.assertTrue(all((dest/r["sheet"]).is_file() for r in info["frames"]))
        self.assertEqual([r["ms"] for r in info["frames"] if "change" in r["reason"]],[400,1200])
        self.assertEqual(len(info["sha256"]),64)

    def test_reviewed_frames_fail_closed(self):
        clip = self.folder/"take.mp4"
        mix_video.ff("-f","lavfi","-i","color=c=black:r=24:s=160x90:d=2","-c:v","libx264",clip)
        dest = event_index.build([clip],self.folder/"index",24)
        row = dict(id=1,name="回头",frame=24,kind="action",status="confirmed",ms=1000)
        def parse(*items):
            (dest/"events.json").write_text(json.dumps(items),encoding="utf8")
            return semantic_events.read(dest,[clip],24,None,2000,{})
        for case in (dict(frame=3),dict(frame=-1),dict(ms=2000),dict(frame=48),
                     dict(status="ambiguous"),dict(status="missing"),dict(id=2)):
            with self.subTest(case=case),self.assertRaises(ValueError):
                parse({**row,**case})
        with self.assertRaisesRegex(ValueError,"重复"):
            parse(row,row)
        anchors,events,notes,_ = parse(row,dict(id=1,name="注视",kind="expression",status="missing"))
        self.assertEqual(len(notes),1)
        self.assertEqual(anchors,[dict(ms=1000,id=1,event_ms=1000)])
        # Adjacent static frames do not establish a unique match.
        hits = semantic_events.match(clip,[clip],[dict(stream=0)],((160,90),24,"cover"),
                                     events[0],20,29)
        self.assertGreater(len(hits),1)
        # Visually similar frames must not rescue a frame outside the selected source span.
        cropped = dict(id=1,start_frame=0,end_frame=48,in_ms=1100,out_ms=3100)
        _,notes = visual_cues.verify(self.folder,[clip],[dict(stream=0)],((160,90),24,"cover"),
                                    [cropped],events,{},lambda *args:[24])
        self.assertEqual(events[0]["status"],"review")
        self.assertTrue(notes)
        with self.assertRaisesRegex(ValueError,"冲突"):
            mix_plan.plan([0,48],24,dict(duration_ms=2000),
                          dict(anchors=[dict(ms=1000,id=1,event_ms=600)]),
                          [dict(id=1,duration_ms=2000)],{},[],False,False,detected=anchors)
        with clip.open("ab") as f:
            f.write(b"changed")
        with self.assertRaisesRegex(ValueError,"素材"):
            parse(row)

    def test_events_and_stems_in_final_render(self):
        video = self.folder/"take.mp4"
        audio = self.folder/"mix.wav"
        voice = self.folder/"人声.wav"
        mix_video.ff("-f","lavfi","-i","testsrc2=r=24:s=160x90:d=3","-c:v","libx264",video)
        mix_video.ff("-f","lavfi","-i","sine=frequency=440:duration=3",audio)
        voice.write_bytes(audio.read_bytes())
        manifest = {"source_sha256":source_digest(audio),"tracks":{voice.name:source_digest(voice)}}
        (self.folder/"stems.json").write_text(json.dumps(manifest),encoding="utf8")
        folder = event_index.build([video],self.folder/"evidence",24)
        event = dict(id=1,kind="camera",status="confirmed",frame=24,ms=1000,name="色块移动")
        (folder/"events.json").write_text(json.dumps([event]),encoding="utf8")
        guide = self.folder/"guide.json"
        guide.write_text(json.dumps(dict(singers=[dict(id=1,offset_ms=0,mouth_roi=[.4,.4,.6,.6])])))
        args = montage.parser().parse_args(list(map(str,[audio,video,"--full","--fps",24,
                "--size","160x90","--guide",guide,"--events",folder,"--check-vocals",self.folder,
                "--out",self.folder/"final"])))
        dest = montage.run(args)
        result = json.loads((dest/"动作核验.json").read_text(encoding="utf8"))
        self.assertEqual(result["events"][0]["output_frame"],24)
        report = json.loads((dest/"演唱复核.json").read_text(encoding="utf8"))
        self.assertEqual(len(report["ranges"][0]["opening"]),72)
        self.assertEqual(report["voice_sha256"],source_digest(voice))
        voice.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"分轨"):
            montage.run(args)


if __name__=="__main__":
    unittest.main()
