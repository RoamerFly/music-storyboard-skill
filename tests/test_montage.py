"""Integration tests using generated beeps, marked footage and real FFmpeg decodes."""
import array
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"skills/music-storyboard/scripts"))
import montage
import mix_video
import mix_timing
import visual_cues


class Montage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.base = Path(temp.name)
        cls.song = cls.base/"测试 音乐.wav"
        pcm = array.array("h")
        for i in range(6*16000):
            t = (i%8000)/16000
            pulse = math.sin(2*math.pi*(70 if i%16000<8000 else 3200)*t)*math.exp(-28*t)
            pcm.append(round(24000*pulse))
        if sys.byteorder!="little":
            pcm.byteswap()
        with wave.open(str(cls.song),"wb") as f:
            f.setparams((1,2,16000,0,"NONE",""))
            f.writeframes(pcm.tobytes())
        cls.red = cls.base/"a '1.mp4"
        cls.blue = cls.base/"二.mp4"
        # White marker starts at 1.6s in the red clip. Both clips contain unwanted 900 Hz.
        for path,src in [(cls.red,"color=red:s=160x90:r=25:d=4,drawbox=color=white:t=fill:enable='between(t,1.6,1.71)'"),
                         (cls.blue,"color=blue:s=90x160:r=30:d=4")]:
            mix_video.ff("-f","lavfi","-i",src,"-f","lavfi","-i","sine=frequency=900:duration=4",
                         "-c:v","libx264","-c:a","aac",path)
        cls.lrc = cls.base/"song.lrc"
        cls.lrc.write_text("[00:00]前奏\n[00:01]走向海边\n[00:03]灯塔亮了",encoding="utf-8")
        cls.guide = cls.base/"guide.json"
        cls.guide.write_text(json.dumps({"clips":[{"id":1,"tags":["灯塔"]},{"id":2,"tags":["海边"]}],
                                        "anchors":[{"id":1,"ms":2500,"event_ms":1600}]}),encoding="utf-8")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.out = self.folder/"out"

    def args(self,*extra):
        return montage.parser().parse_args(list(map(str,[self.song,self.red,self.blue,"--start",1000,
            "--length",4000,"--fps",30,"--size","160x90","--fit","cover",*extra])))

    def edit(self,*extra):
        path = montage.run(self.args("--out",self.out,*extra))
        record = json.loads((path/"timeline.json").read_text(encoding="utf-8"))
        return path,record

    def test_lyrics_real_frames_audio_and_relative_time(self):
        path,record = self.edit("--mode","lyrics","--lrc",self.lrc,"--guide",self.guide)
        self.assertEqual([s["id"] for s in record["shots"]],[2,1])
        self.assertEqual(record["shots"][1]["in_ms"],1100)
        self.assertEqual([s["matched"] for s in record["shots"]],[["海边"],["灯塔"]])
        self.assertIn("00:00:00,000 --> 00:00:02,000",(path/"歌词字幕.srt").read_text(encoding="utf-8"))
        video = path/"混剪.mp4"
        raw = subprocess.check_output(["ffmpeg","-v","error","-i",str(video),"-an","-vf",
              "scale=1:1,format=rgb24","-f","rawvideo","pipe:1"])
        self.assertEqual(len(raw),120*3)
        colors = list(zip(raw[::3],raw[1::3],raw[2::3]))
        self.assertTrue(all(b>r for r,g,b in colors[:60]))
        self.assertGreater(colors[60][0],200)
        self.assertLessEqual(abs(next(i for i,c in enumerate(colors) if min(c)>200)-75),1)
        audio = array.array("h",subprocess.check_output(["ffmpeg","-v","error","-i",str(video),
                            "-vn","-ar","16000","-ac","1","-f","s16le","pipe:1"]))
        if sys.byteorder!="little":
            audio.byteswap()
        def amplitude(hz):
            return abs(sum(x*math.sin(2*math.pi*hz*i/16000) for i,x in enumerate(audio[:1600])))
        self.assertGreater(amplitude(70),30*amplitude(900))

    def test_rhythm_ignores_lyrics(self):
        path,x = self.edit("--mode","rhythm","--every",1,"--plan-only")
        path2,y = self.edit("--mode","rhythm","--every",1,"--lrc",self.lrc,"--plan-only")
        self.assertEqual(x["shots"],y["shots"])
        self.assertEqual(path2.name,"out-v02")
        self.assertFalse((path/"混剪.mp4").exists())
        self.assertTrue((path2/"歌词字幕.srt").exists())
        self.assertGreaterEqual(len(x["shots"]),4)

    def test_detect_then_verify_mixed_fps(self):
        # A 25 fps source, 30 fps output and a search window away from zero.
        self.guide = self.folder/"flash.json"
        guide = {"detections":[{"name":"灯光</script>","id":1,"ms":2500,"window_ms":[1200,1900],
                  "roi":[.1,.2,.9,.8],"rgb":[[220,220,220],[255,255,255]],
                  "threshold":.5,"edge":"enter"}],
                 "singers":[{"id":2,"offset_ms":0,"ranges":[[0,2000]],
                             "mouth_roi":[.3,.4,.7,.6]}]}
        self.guide.write_text(json.dumps(guide),encoding="utf8")
        path,plan = self.edit("--cuts","2000","--guide",self.guide)
        review = json.loads((path/plan["visual_review"]).read_text(encoding="utf8"))
        ev = review["events"][0]
        self.assertEqual((ev["source_frame"],ev["target_frame"]),(48,75))
        self.assertEqual(ev["status"],"matched")
        self.assertLessEqual(abs(ev["output_frame"]-75),1)
        self.assertTrue((path/ev["sheet"]).stat().st_size>100)
        self.assertNotIn("灯光</script>",(path/"动作复核.html").read_text(encoding="utf8"))
        self.assertEqual(ev["sheet_frames"][2],75)
        self.assertEqual(review["singer_regions"][0]["compared_frames"],60)
        self.assertEqual(review["singer_regions"][0]["status"],"review")  # frozen blue
        self.assertTrue(plan["warnings"])
        guide["detections"][0]["edge"] = "exit"
        self.guide.write_text(json.dumps(guide),encoding="utf8")
        path,plan = self.edit("--cuts","2000","--guide",self.guide,"--plan-only")
        review = json.loads((path/plan["visual_review"]).read_text(encoding="utf8"))
        self.assertFalse(review["rendered"])
        self.assertFalse((path/"动作复核.html").exists())
        self.assertEqual(review["events"][0]["source_frame"],52)
        self.assertEqual(review["events"][0]["status"],"planned")
        self.assertNotIn("output_frame",review["events"][0])

    def test_missing_or_ambiguous_visual_evidence(self):
        self.guide = self.folder/"missing.json"
        rule = {"id":2,"name":"闪光","ms":2500,"edge":"enter","threshold":.1,
                "roi":[0,0,1,1]}
        self.guide.write_text(json.dumps({"detections":[rule]}),encoding="utf8")
        with self.assertRaisesRegex(ValueError,"检出 0"):
            self.edit("--cuts","2000","--guide",self.guide)
        self.assertFalse(self.out.exists())
        rule.update(id=1,hold=1)
        self.guide.write_text(json.dumps({"detections":[rule]}),encoding="utf8")
        with self.assertRaisesRegex(ValueError,"检出 2"):
            self.edit("--cuts","2000","--guide",self.guide)
        rule["window_ms"] = [1400,1700]
        self.guide.write_text(json.dumps({"detections":[rule]}),encoding="utf8")
        _,plan = self.edit("--cuts","2000","--guide",self.guide,"--plan-only")
        self.assertEqual(plan["shots"][1]["in_ms"],1100)
        rule["file"] = "wrong.mp4"
        self.guide.write_text(json.dumps({"detections":[rule]}),encoding="utf8")
        with self.assertRaisesRegex(ValueError,"文件名"):
            self.edit("--cuts","2000","--guide",self.guide)
        self.assertFalse((self.folder/"out-v02").exists())

    def test_threshold_and_word_selection(self):
        self.assertEqual(visual_cues.transitions([0,0,1,0,0,1,1,0,0,1,1],"enter",.4,2),[5,9])
        for roi in ([0,0,0,1],[-.1,0,1,1],[0,0,1,True]):
            with self.assertRaises(ValueError):
                visual_cues.region(roi)
        words = {"lines":[{"text":"看，看看","words":[{"ms":50},{"ms":210,"review":True},{"ms":425}]}]}
        with self.assertRaisesRegex(ValueError,"occurrence"):
            visual_cues.target({"word":"看"},words)
        self.assertEqual(visual_cues.target({"word":"看","occurrence":2},words),(210,True))
        self.assertEqual(visual_cues.target({"word":"看看","occurrence":2},words),(210,True))

    def test_kicks_not_high_notes(self):
        hits = mix_timing.bass_hits(self.song)[:4]
        self.assertEqual([round(h["ms"]/100)*100 for h in hits],[0,1000,2000,3000])
        _,r = self.edit("--mode","drums","--plan-only")
        self.assertEqual([s["start_frame"] for s in r["shots"]],[0,30,60,90])

    def test_bpm_and_custom_cuts(self):
        _,record = self.edit("--bpm",120,"--phase",200,"--every",2,"--plan-only")
        self.assertEqual(record["timing"]["requested_cuts_ms"],[700,1700,2700])
        _,r = self.edit("--mode","drums","--cuts","863,2752","--plan-only")
        self.assertEqual([s["start_frame"] for s in r["shots"]],[0,26,83])

    def test_theme_with_drums_and_allowed_ranges(self):
        g = self.folder/"g.json"
        g.write_text(json.dumps({"clips":[{"id":1,"in_ms":1000,"out_ms":3000,"tags":["离别"]},
                                          {"id":2,"tags":["相遇"]}],
            "themes":[{"ms":0,"end_ms":2000,"tags":["相遇"]},{"ms":2000,"tags":["离别"]}]}))
        _,r = self.edit("--mode","drums","--every",2,"--match","--guide",g,"--plan-only")
        self.assertEqual([s["id"] for s in r["shots"]],[2,1])
        self.assertEqual(r["shots"][1]["in_ms"],1000)

    def test_reuse_is_opt_in(self):
        g = self.folder/"g.json"
        g.write_text('{"clips":[{"id":1,"out_ms":2000}]}')
        with self.assertRaises(ValueError):
            self.edit("--guide",g,"--cuts",2000)
        self.assertFalse(self.out.exists())
        _,r = self.edit("--guide",g,"--cuts",2000,"--allow-reuse","--plan-only")
        self.assertTrue(r["shots"][1]["reused"])

    def test_inspection(self):
        path = montage.run(self.args("--inspect",self.out))
        self.assertEqual(len(list(path.glob("*.jpg"))),2)
        self.assertEqual(json.loads((path/"catalog.json").read_text(encoding="utf-8"))[1]["width"],90)

    def test_full_track_and_reserved_shot(self):
        args = montage.parser().parse_args(list(map(str,[self.song,self.red,self.blue,"--full",
            "--cuts","2000,4000","--out",self.out,"--plan-only"])))
        args.guide = self.folder/"reserved.json"
        args.guide.write_text(json.dumps({"clips":[{"id":1,"out_ms":2000},{"id":2}],
            "anchors":[{"id":1,"ms":4500,"event_ms":500}]}))
        path = montage.run(args)
        rec = json.loads((path/"timeline.json").read_text(encoding="utf-8"))
        self.assertEqual(rec["duration_ms"],6000)
        self.assertEqual([s["id"] for s in rec["shots"]],[2,2,1])

    def test_invalid_requests(self):
        for options in [("--mode","lyrics"),("--cuts","1,2"),("--length",6000),("--cuts",2000,"--bpm",120),
                        ("--mode","hybrid","--lrc",self.lrc),("--mode","drums","--bpm",120)]:
            with self.subTest(options=options),self.assertRaises(ValueError):
                self.edit(*options)
        self.assertFalse(self.out.exists())


if __name__=="__main__":
    unittest.main()
