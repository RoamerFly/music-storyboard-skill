"""CPU-only controls for the timestamp topology and the editing hand-off."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/music-storyboard/scripts"))
import align_lyrics
import direct
import deliver
import karaoke
import mix_video
import montage
import score
import stems


class Vocals(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.data = dict(version=1,duration_ms=2000,lines=[dict(ms=100,end_ms=2000,text="风，雨。",
                      words=[dict(ms=100,char="风"),dict(ms=960,char="雨")])])

    def test_repeated_character_needs_blank(self):
        x = [[1,0,0],[0,1,0],[1,0,0],[0,1,0],[0,0,1]]
        self.assertEqual(align_lyrics.forced_path(x,[1,1,2]),[1,3,4])
        with self.assertRaises(ValueError):
            align_lyrics.forced_path(x[:2],[1,1])

    def test_never_equal_space_missing_characters(self):
        with self.assertRaises(ValueError):
            align_lyrics.align_rows([(0,1500,"一二三")],[],{"一":1,"二":2})
        with self.assertRaises(ValueError):
            align_lyrics.align_rows([(0,1500,"ABC")],[],{})

    def test_compare_views_keep_complete_path(self):
        def line(ms,weak):
            return [dict(ms=100,words=[dict(ms=ms,top_match=not weak,review=weak,
                 logit_gap=int(weak)),dict(ms=700,top_match=True,review=False,logit_gap=0)])]
        row = align_lyrics.combine(line(310,True),line(130,False),True)[0]
        self.assertEqual(row["basis"],"vocals")
        self.assertEqual(row["words"][0]["ms"],100)
        self.assertIn("disagreement",row["words"][0]["issues"])

    def test_karaoke_roundtrip_and_validation(self):
        ass = karaoke.render(self.data)
        self.assertIn(r"{\kf86}风，{\kf104}雨。",ass)
        with self.assertRaises(ValueError):
            karaoke.check(self.data,2000,[(100,2000,"雨")])
        with self.assertRaises(ValueError):
            karaoke.check(self.data,2400)
        self.data["lines"][0]["words"][1]["ms"] = 101
        with self.assertRaises(ValueError):
            karaoke.render(self.data)

    def test_shot_stem_and_replacement_guard(self):
        audio = self.path/"song.wav"
        subprocess.run([sys.executable,str(ROOT/"demo/compose.py"),str(audio)],check=True)
        score.analyze(audio,self.path)
        p = direct.read(ROOT/"demo/plan.json")
        p["shots"][1]["role"]="singer"
        direct.save(self.path/"plan.json",p)
        first = deliver.deliver(audio,self.path,self.path/"base")
        target = self.path/"人声.wav"
        mix_video.ff("-f","lavfi","-i","sine=frequency=640:duration=15",target)
        direct.save(self.path/"stems.json",dict(source_sha256=score.source_digest(first/"配乐.wav"),
                    tracks={target.name:score.source_digest(target)}))
        second = deliver.deliver(audio,self.path,self.path/"with",stems_dir=self.path)
        with wave.open(str(second/"演唱镜头/shot-02-vocals.wav")) as f:
            self.assertEqual(f.getnframes(),f.getframerate()*6)
        meta = direct.read(self.path/"stems.json")
        direct.save(self.path/"stems.json",dict(meta,weak_vocals=True))
        with self.assertRaisesRegex(ValueError,"过弱"):
            stems.verified(self.path,target.name,first/"配乐.wav")
        direct.save(self.path/"stems.json",meta)
        target.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            stems.verified(self.path,target.name,first/"配乐.wav")

    def test_real_burn_and_unrelated_audio_rejected(self):
        master = self.path/"mix.wav"
        mix_video.ff("-f","lavfi","-i","sine=frequency=523:duration=2",master)
        take = self.path/"take.mp4"
        mix_video.ff("-f","lavfi","-i","color=black:s=320x180:r=25:d=2",take)
        marks = self.path/"words.json"
        self.data["input_sha256"] = score.source_digest(master)
        direct.save(marks,self.data)
        opts = montage.parser().parse_args([str(master),str(take),"--full","--singer-offset","0",
                    "--size","320x180","--fps","25","--words",str(marks),"--burn-lyrics",
                    "--out",str(self.path/"edited")])
        result = montage.run(opts)
        self.assertIn("风，雨。",(result/"歌词字幕.srt").read_text(encoding="utf8"))
        self.assertTrue(json.loads((result/"timeline.json").read_text(encoding="utf8"))["overlay"]["karaoke"])
        self.data["input_sha256"] = "stale"
        direct.save(marks,self.data)
        with self.assertRaises(ValueError):
            montage.run(opts)


if __name__=="__main__":
    unittest.main()
