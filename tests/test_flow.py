import json
import subprocess
import tempfile
import sys
import unittest
import wave
from pathlib import Path
from unittest.mock import patch, MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"skills/music-storyboard/scripts"))
import score
import direct
import highlights
import deliver
import subtitles


class Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.fixture = Path(temp.name)
        cls.music = cls.fixture / "platform.wav"
        subprocess.run([sys.executable, str(ROOT/"demo/compose.py"), str(cls.music)],check=True)
        score.analyze(cls.music,cls.fixture)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.out = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.s = direct.read(self.fixture/"score.json")
        self.p = direct.read(ROOT/"demo/plan.json")

    def test_demo(self):
        s = score.analyze(self.music,self.out)
        self.assertAlmostEqual(s["tempo_hint_bpm"],120,delta=2)
        self.assertEqual(max(s["onsets"],key=lambda h:h["strength"])["ms"],10000)
        self.assertLess(max(s["rms_250ms"][36:40]),.01)
        self.assertEqual(score.features(bytes(32000))[:2],([],None))

    def test_lyric_coordinates(self):
        lrc = self.out/"车站.lrc"
        lrc.write_text("[offset:100]\n[00:01.10]送别\n[00:05.35][00:07.350]我决定留下\n[00:10.10]结束",encoding="utf8")
        s = score.analyze(self.music, self.out,4000,6000,lrc)
        self.assertEqual([l["ms"] for l in s["lrc"]],[-3000,1250,3250])
        self.assertEqual(s["duration_ms"],6000)
        lrc.write_text("只有文本",encoding="utf8")
        self.assertEqual(score.lyrics(lrc,0,8000),([],"只有文本"))

    def test_highlights_and_delivery_audio(self):
        music=self.music
        picks=highlights.shortlist(music,3000,3)
        self.assertEqual(len(picks),3)
        starts=sorted(p["start_ms"] for p in picks)
        self.assertTrue(all(y-x>=3000 for x,y in zip(starts,starts[1:])))
        wav=highlights.cut(music,self.out,10000,3000,12,140)
        with wave.open(str(wav),"rb") as src:
            self.assertEqual(src.getnframes(),3*src.getframerate())
        shots=direct.compile_plan(self.s,self.p)
        with self.assertRaises(ValueError):
            direct.export(self.out,self.s,self.p,shots,soundtrack=wav)
        with self.assertRaises(FileExistsError):
            highlights.cut(music,self.out,0,3000)

    def test_standalone_prompts_with_continuous_media(self):
        direct.save(self.out/"score.json", self.s)
        direct.save(self.out/"lyrics-review.json", {
            **{k:self.s[k] for k in ("source","source_start_ms","duration_ms")},
            "cues":[dict(ms=9700,end_ms=10600,text="窗外的风景")],
        })
        direct.save(self.out/"plan.json",self.p)
        folder = deliver.deliver(self.music,self.out,self.out/"split",max_clip_ms=10000)
        self.assertEqual({p.name for p in folder.iterdir()},
                         {"视频提示词-01.txt","视频提示词-02.txt","歌词字幕.srt","配乐.wav"})
        a,b = [p.read_text(encoding="utf8") for p in sorted(folder.glob("*.txt"))]
        self.assertTrue(a.startswith("10 秒。"+self.p["lock"]))
        self.assertTrue(b.startswith("5 秒。"+self.p["lock"]))
        self.assertIn("首帧",b)
        self.assertIn("0–2 秒",b)
        self.assertIn("4–5 秒",b)
        self.assertNotIn("10 秒",b)
        self.assertIn("00:00:09,700 --> 00:00:10,600",(folder/"歌词字幕.srt").read_text(encoding="utf8"))
        with wave.open(str(folder/"配乐.wav")) as src:
            self.assertEqual(src.getnframes(),15*src.getframerate())

    def test_prompt_limit_preserves_actions(self):
        with self.assertRaisesRegex(ValueError,"第 2 镜"):
            deliver.prompt_files(self.s,self.p,5000)
        with self.assertRaisesRegex(ValueError,"正整数"):
            deliver.prompt_files(self.s,self.p,0)
        parts = deliver.prompt_files(self.s,self.p,6000)
        self.assertEqual(len(parts),3)
        self.assertIn("0–1 秒",parts["视频提示词-02.txt"])
        self.assertEqual(deliver.prompt_files(self.s,self.p,15000),
                         {"视频提示词.txt": deliver.visual_prompt(self.s,self.p)})

    def test_visual_only_clips(self):
        for cue in ("跟随BGM转身","听到副歌","开始演唱","按节奏闪烁","无需audio输入"):
            self.p["shots"][-1]["ending"]=cue
            with self.assertRaisesRegex(ValueError,"声音指令"):
                deliver.prompt_files(self.s,self.p,6000)
        self.p["shots"][-1]["ending"]="合上音乐盒。"
        self.assertIn("音乐盒",deliver.prompt_files(self.s,self.p,6000)["视频提示词-03.txt"])

    def test_continuity(self):
        self.s["source_start_ms"]=35000
        self.p["shots"][1]["start"]=4037
        shots=direct.compile_plan(self.s,self.p)
        self.assertEqual(sum(s["end_frame"]-s["start_frame"] for s in shots),360)
        self.assertEqual(shots[1]["events"][0]["local_ms"],963)
        self.assertEqual(shots[1]["events"][0]["source_ms"],40000)
        self.p["shots"][1]["events"][0]["ms"]=10000
        with self.assertRaises(ValueError):
            direct.compile_plan(self.s,self.p)

    def test_phrase_check_is_optional_and_protects_both_ends(self):
        data = dict(coverage_start_ms=0, coverage_end_ms=15000, uncertainty_ms=0,
                    phrases=[dict(ms=1000,end_ms=7000), dict(ms=7600,end_ms=12500)])
        peak = highlights.shortlist(self.music, 8000, 1)[0]
        item = highlights.shortlist(self.music, 8000, 1, data)[0]
        self.assertEqual(peak["start_ms"], item["start_ms"])
        self.assertNotIn("phrase_check", peak)
        result = item["phrase_check"]
        # At zero uncertainty the exact end of the first phrase is a valid cut.
        self.assertEqual(result["status"], "candidate")
        self.assertEqual((result["start_ms"], result["end_ms"]), (7000, 15000))
        data["uncertainty_ms"] = 100
        guarded = highlights.shortlist(self.music, 8000, 1, data)[0]["phrase_check"]
        self.assertEqual(guarded["status"], "review")
        # Check a narrow gap at both ends of a fixed-length window.
        power = list(range(151))
        data["phrases"] = [dict(ms=2000,end_ms=4900),dict(ms=5200,end_ms=12900),
                           dict(ms=13100,end_ms=14800)]
        data["uncertainty_ms"] = 100
        checked = highlights.phrase_candidate(power,48,80,highlights.phrase_intervals(data))
        self.assertEqual((checked["start_ms"],checked["end_ms"]), (5000,13000))
        data["uncertainty_ms"] = 300
        self.assertEqual(highlights.phrase_candidate(power,48,80,
            highlights.phrase_intervals(data))["status"], "review")
        del data["phrases"][0]["end_ms"]
        with self.assertRaisesRegex(ValueError, "句首"):
            highlights.phrase_intervals(data)

    def test_source_content_replacement(self):
        direct.save(self.out/"score.json",self.s)
        direct.save(self.out/"plan.json",self.p)
        other=self.out/self.music.name
        other.write_bytes(self.music.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "同名素材"):
            deliver.deliver(other,self.out,self.out/"output")
        self.assertFalse((self.out/"output").exists())

    def test_reject_lyric_quotes_before_preview(self):
        self.s["lrc"]=[dict(ms=300,text="回家")]
        self.p["shots"][0]["events"][0]["action"]="招牌上写着“回家”。"
        with self.assertRaisesRegex(ValueError,"复述"):
            direct.compile_plan(self.s,self.p)
        self.p["shots"][0]["events"][0]["action"]="她沿小路回家。"
        self.assertTrue(direct.compile_plan(self.s,self.p))
        self.s["untimed_text"]="她沿小路回家"
        pending = subtitles.reviewed_score(self.s, [], {"status":"unverified"})
        with self.assertRaisesRegex(ValueError,"复述"):
            direct.compile_plan(pending,self.p)
        instrumental = subtitles.reviewed_score(self.s, [], {"status":"instrumental"})
        self.assertTrue(direct.compile_plan(instrumental,self.p))

    def test_api_mock(self):
        (self.out/"excerpt.wav").write_bytes(b"mock")
        img=self.out/"ref.png"
        vid=self.out/"motion.mp4"
        for f in (img,vid):
            f.write_bytes(b"mock")
        mock = MagicMock()
        def line(delta):
            return b"data: "+json.dumps({"choices":[{"delta":delta}]}).encode()
        mock.open.return_value.__enter__.return_value = [
            line({"reasoning_content":"ignored"}),line({"content":json.dumps(self.p)}),b"data: [DONE]"]
        with patch.dict("os.environ",DASHSCOPE_API_KEY="dummy",DASHSCOPE_WORKSPACE_ID="test"),patch("urllib.request.build_opener",return_value=mock):
            self.assertEqual(direct.request_plan(self.out,self.s,img,vid), self.p)
        parts=json.loads(mock.open.call_args[0][0].data)["messages"][0]["content"]
        self.assertEqual([p["type"] for p in parts],["text","input_audio","image_url","video_url"])
        self.assertNotIn(self.s["source_sha256"], parts[0]["text"])
        self.assertNotIn(self.s["source"], parts[0]["text"])

    def test_visual_ranges_and_private_notes(self):
        self.p["shots"][1]["why"]="随音乐转场"
        shots=direct.compile_plan(self.s,self.p)
        (self.out/"excerpt.wav").write_bytes(b"preview")
        direct.export(self.out,self.s,self.p,shots)
        self.assertIn("0–1 秒",shots[1]["prompt"])
        self.assertIn("首帧",shots[2]["prompt"])
        self.assertIn("10 秒切镜",deliver.visual_prompt(self.s,self.p))
        self.assertIn("4–5 秒",(self.out/"full-prompt.txt").read_text(encoding="utf8"))
        for path in ("full-prompt.txt","prompts.md"):
            self.assertNotRegex((self.out/path).read_text(encoding="utf8"),direct.SOUND_CUE)
        self.p["shots"][0]["events"][0]["action"]="唱到那一句再抬头"
        with self.assertRaises(ValueError):
            direct.compile_plan(self.s,self.p)

    def test_untrusted_text(self):
        self.p["title"]="</script><script>notCode()</script>"
        (self.out/"excerpt.wav").write_bytes(b"test")
        direct.export(self.out,self.s,self.p,direct.compile_plan(self.s,self.p))
        page=(self.out/"listen.html").read_text(encoding="utf8")
        self.assertNotIn(self.p["title"],page)

    def test_delivery_pair_and_versioning(self):
        music = self.music
        dest = self.out/"成品"/"末班车"
        direct.save(self.out/"score.json", self.s)
        direct.save(self.out/"plan.json", self.p)
        first = deliver.deliver(music, self.out, dest)
        self.assertEqual({f.name for f in first.iterdir()}, {"视频提示词.txt","配乐.wav"})
        with wave.open(str(first/"配乐.wav")) as clip:
            self.assertEqual(clip.getnframes(), 15*clip.getframerate())
        original = (first/"视频提示词.txt").read_text(encoding="utf-8")
        self.assertNotRegex(original, direct.SOUND_CUE)
        self.assertIn("14–15 秒",original)
        self.p["lock"] += "黑白画面。"
        direct.save(self.out/"plan.json", self.p)
        second = deliver.deliver(music, self.out, dest, fmt="mp3")
        self.assertEqual(second.name,"末班车-v02")
        self.assertEqual({f.name for f in second.iterdir()}, {"视频提示词.txt","配乐.mp3"})
        self.assertEqual((first/"视频提示词.txt").read_text(encoding="utf-8"),original)

    def test_rejected_export_leaves_no_delivery(self):
        music = self.music
        dest = self.out/"成品"
        direct.save(self.out/"plan.json", self.p)
        score.analyze(music,self.out,start=10000,length=15000)
        with self.assertRaisesRegex(ValueError,"超出原曲"):
            deliver.deliver(music,self.out,dest)
        self.s["lrc"]=[{"ms":500,"text":self.p["shots"][0]["scene"]}]
        direct.save(self.out/"score.json", self.s)
        with self.assertRaisesRegex(ValueError,"复述"):
            deliver.deliver(music,self.out,dest)
        self.assertFalse(dest.exists())

    def test_subtitle_export_and_verified_text(self):
        music=self.music
        self.s["lrc"]=[{"ms":-1200,"text":"前一句"},{"ms":250,"text":"晚风，停在窗前"},
                       {"ms":4300,"text":""},{"ms":5200,"text":"灯影落进掌心"}]
        review={k:self.s[k] for k in ("source","source_start_ms","duration_ms")}
        review.update(status="official",source_url="https://test.example/track",
                      reference_text="晚风停在窗前 灯影落进掌心")
        for name,data in (("score",self.s),("plan",self.p),("lyrics-review",review)):
            direct.save(self.out/(name+".json"),data)
        folder=deliver.deliver(music,self.out,self.out/"字幕成品")
        self.assertEqual({p.name for p in folder.iterdir()},
                         {"配乐.wav","视频提示词.txt","歌词字幕.srt"})
        lyrics=(folder/"歌词字幕.srt").read_text(encoding="utf8")
        self.assertIn("00:00:00,250 --> 00:00:04,300",lyrics)
        self.assertIn("00:00:05,200 --> 00:00:15,000",lyrics)
        self.assertNotIn("前一句",lyrics)
        self.assertNotIn("晚风",(folder/"视频提示词.txt").read_text(encoding="utf8"))
        review["reference_text"]="错别字"
        with self.assertRaisesRegex(ValueError,"字词差异"):
            subtitles.cues(self.s,review)
        self.s["source_start_ms"]+=2000
        with self.assertRaisesRegex(ValueError,"选段不符"):
            subtitles.read_review(self.out,self.s)

    def test_reviewed_subtitles_boundaries(self):
        review={"cues":[{"ms":-50,"end_ms":1000,"text":"跨入"},
                        {"ms":3000,"end_ms":15500,"text":"跨出"},
                        {"ms":15000,"text":"下一句"}]}
        self.assertEqual(subtitles.cues(self.s,review),[(0,1000,"跨入"),(3000,15000,"跨出")])
        review["cues"][0]["end_ms"]=3500
        with self.assertRaisesRegex(ValueError,"重叠"):
            subtitles.cues(self.s,review)
        self.assertEqual(subtitles.cues(self.s,{"status":"instrumental"}),[])


if __name__=="__main__":
    unittest.main()
