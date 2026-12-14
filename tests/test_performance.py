"""Exercise synchronized takes with real encodes and synthetic reference audio."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/music-storyboard/scripts"))
import deliver
import direct
import lipsync
import mix_video
import montage
import performance
import score


class Singer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        cls.music = cls.folder/"master.wav"
        subprocess.run([sys.executable,str(ROOT/"demo/compose.py"),str(cls.music)],check=True)
        cls.face = cls.folder/"singer.mp4"
        cls.story = cls.folder/"cut.mp4"
        # First visible white frame is 1.4 s, the master starts at 0.4 s.
        mix_video.ff("-f","lavfi","-i","color=red:s=160x90:r=25:d=7,drawbox=color=white:t=fill:enable='between(t,1.4,1.51)'",
                     "-i",cls.music,"-af","adelay=400:all=1,volume=0.5","-t",7,
                     "-c:v","libx264","-c:a","aac",cls.face)
        mix_video.ff("-f","lavfi","-i","color=blue:s=160x90:r=25:d=6","-c:v","libx264",cls.story)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def edit(self,*args):
        opts = montage.parser().parse_args(list(map(str,[self.music,*args,"--fps",25,
                "--size","160x90","--length",6000,"--out",self.work/"edited"])))
        result = montage.run(opts)
        return result,json.loads((result/"timeline.json").read_text(encoding="utf-8"))

    def test_auto_single_and_render(self):
        out,data = self.edit(self.face,"--singer-offset","auto")
        self.assertAlmostEqual(data["singers"]["1"]["offset_ms"],400,delta=10)
        self.assertEqual(len(data["shots"]),1)
        raw = subprocess.check_output(["ffmpeg","-v","error","-i",str(out/"混剪.mp4"),"-an",
                                     "-vf","scale=1:1,format=gray","-f","rawvideo","pipe:1"])
        self.assertEqual(len(raw),150)
        self.assertLessEqual(abs(next(i for i,x in enumerate(raw) if x>220)-25),1)

    def test_manual_performance_with_story_and_titles(self):
        guide = self.work/"guide.json"
        guide.write_text(json.dumps({"singers":[{"id":1,"offset_ms":400,"ranges":[[0,2000],[4000,6000]]}]}))
        lrc = self.work/"test.lrc"
        lrc.write_text("[00:00]Bright lights\n[00:03]Sunset",encoding="utf-8")
        out,data = self.edit(self.face,self.story,"--bpm",120,"--every",4,"--guide",guide,
                           "--title","Demo","--artist","Singer","--lrc",lrc,"--burn-lyrics","--no-srt")
        self.assertEqual([s["role"] for s in data["shots"]],["singer","story","singer"])
        self.assertEqual([s["in_ms"] for s in data["shots"] if s["role"]=="singer"],[400,4400])
        self.assertFalse((out/"歌词字幕.srt").exists())
        self.assertTrue((out/"混剪.mp4").exists())
        pixels = subprocess.check_output(["ffmpeg","-v","error","-ss","0.64","-i",str(out/"混剪.mp4"),"-frames:v","1","-vf","format=gray","-f","rawvideo","pipe:1"])
        self.assertGreater(max(pixels),170)

    def test_missing_audio_conflicts_and_ambiguity(self):
        with self.assertRaisesRegex(ValueError,"声轨"):
            self.edit(self.story,"--singer-offset","auto")
        guide = self.work/"guide.json"
        guide.write_text('{"singers":[{"id":1,"offset_ms":400,"ranges":[[0,2000]]}]}')
        with self.assertRaisesRegex(ValueError,"边界"):
            self.edit(self.face,self.story,"--guide",guide,"--cuts","3000")
        with patch.object(performance,"envelope",return_value=[1.,3.]*300),self.assertRaisesRegex(ValueError,"不可靠"):
            performance.estimate([1.,3.]*300,self.face,0)
        self.assertFalse((self.work/"edited").exists())

    def test_shot_audio_and_clean_prompt(self):
        plan = direct.read(ROOT/"demo/plan.json")
        plan["shots"][1]["role"]="singer"
        plan["shots"][1]["scene"]="正面中近景，话筒低于唇线，双唇微启。"
        s = score.analyze(self.music,self.work)
        review={k:s[k] for k in ("source","source_start_ms","duration_ms")}
        review["cues"] = [{"ms":3500,"end_ms":5400,"text":"一缕微光"},{"ms":8300,"end_ms":10100,"text":"那朵云"}]
        direct.save(self.work/"lyrics-review.json",review)
        direct.save(self.work/"plan.json",plan)
        standard = deliver.deliver(self.music,self.work,self.work/"standard")
        self.assertEqual({p.name for p in standard.iterdir()}, {"视频提示词.txt","配乐.wav","歌词字幕.srt"})
        out = deliver.deliver(self.music,self.work,self.work/"ready",singer_kit=True)
        bundle = out/"演唱镜头"
        self.assertEqual(len(list(bundle.glob("*.wav"))),1)
        with wave.open(str(bundle/"shot-02.wav")) as part,wave.open(str(self.music)) as full:
            full.setpos(full.getframerate()*4)
            self.assertEqual(part.readframes(part.getnframes()),full.readframes(full.getframerate()*6))
        self.assertNotRegex((bundle/"shot-02.txt").read_text(encoding="utf-8"),direct.SOUND_CUE)
        self.assertIn("00:00:00,000 --> 00:00:01,400",(bundle/"shot-02.srt").read_text(encoding="utf-8"))
        self.assertTrue(direct.read(bundle/"shots.json")[0]["crosses_caption"])
        review["status"]="instrumental"
        direct.save(self.work/"lyrics-review.json",review)
        with self.assertRaisesRegex(ValueError,"无人声"):
            deliver.deliver(self.music,self.work,self.work/"new")

    def test_backend_contract_and_master_mux(self):
        music = self.work/"mix.wav"
        voice = self.work/"vocals.wav"
        mix_video.ff("-i",self.music,"-t",6,music)
        mix_video.ff("-f","lavfi","-i","anullsrc=r=16000:cl=mono:d=6",voice)
        def fixture(engine,model,backend,video,audio,folder):
            with wave.open(str(audio)) as wav:
                self.assertEqual(wav.getframerate(),16000)
                self.assertFalse(any(wav.readframes(wav.getnframes())))
            (folder/"latentsync_video.json").write_text(json.dumps(dict(
                format="rgb24",width=160,height=90,frames=152,fps=25)))
            (folder/"latentsync_video_rgb24.rgb").write_bytes(bytes([22,15,11])*160*90*152)
        with patch.object(lipsync,"infer",side_effect=fixture):
            out = lipsync.sync(self.story,music,self.work/"result",vocals=voice,
                                engine=Path(sys.executable),model=music)
        v,a = mix_video.probe(out/"演唱.mp4")["streams"]
        self.assertEqual(int(v["nb_frames"]),150)
        self.assertAlmostEqual(float(a["duration"]),6,delta=.025)
        decoded = subprocess.check_output(["ffmpeg","-v","error","-i",str(out/"演唱.mp4"),
                     "-vn","-ac","1","-f","s16le","pipe:1"])
        self.assertTrue(any(decoded))
        with self.assertRaisesRegex(ValueError,"等长"):
            lipsync.sync(self.face,music,self.work/"bad",engine=Path(sys.executable),model=music)


if __name__=="__main__":
    unittest.main()
