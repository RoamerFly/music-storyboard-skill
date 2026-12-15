from pathlib import Path
import csv
import sys
import tempfile
import unittest
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/music-storyboard/scripts"))
import direct
import full_mv


def section(name, start, cast):
    shot = dict(start=0, name="抬头", scene="中景。", why="留白",
                events=[dict(ms=1500, action="云影向右移。")], ending="镜头静止。")
    return dict(name=name, start=start, cast=cast, shots=[shot])


class FullMV(unittest.TestCase):
    def setUp(self):
        self.a = section("初见", 0, ["甲", "乙"])
        self.b = section("过场", 5000, [])
        self.c = section("重逢", 10000, ["甲"])
        self.plan = dict(title="远行", arc="归来", lock="9:16竖屏。", reference_images=1,
                         characters={"甲": dict(appearance="短发少年。", default="日常",
                                                outfits={"日常":"白衫。","冬":"蓝袄。"}),
                                     "乙": dict(appearance="长发姑娘。")},
                         sections=[self.a, self.b, self.c])
        self.track = dict(duration_ms=15000, fps=24)

    def compile(self, **cfg):
        return full_mv.compile_batch(self.track, self.plan, cfg)

    def test_cast_and_costume_across_cutaway(self):
        self.a["wardrobe"] = {"甲":"冬"}
        with self.assertRaisesRegex(ValueError, "transition"):
            self.compile()
        self.a["transition"] = "入冬"
        self.b["reference_images"] = 0
        files, report = self.compile(max_images=1)
        first, middle, last = files.values()
        self.assertIn("短发少年。蓝袄。长发姑娘。", first)
        self.assertNotIn("少年", middle)
        self.assertNotIn("姑娘", middle)
        self.assertIn("蓝袄", last)
        self.assertNotIn("姑娘", last)
        self.assertEqual([p["reference_images"] for p in report["parts"]], [1,0,1])

    def test_bad_cast_or_outfit(self):
        for cast, clothes in [(["甲","甲"], {}), (["丙"], {}), (["甲"], {"乙":"冬"}),
                              (["乙"], {"乙":"冬"}), (["甲"], {"甲":"春"})]:
            self.c.update(cast=cast, wardrobe=clothes)
            with self.subTest(cast=cast, clothes=clothes), self.assertRaisesRegex(ValueError, "第 3 段"):
                self.compile()

    def test_persistent_prop(self):
        self.a["shots"][0]["out_state"] = {"伞":"展开"}
        self.c["shots"][0]["in_state"] = {"伞":"合拢"}
        with self.assertRaisesRegex(ValueError, "第 3 段.*伞"):
            self.compile()
        self.c["reset"] = ["伞"]
        with self.assertRaisesRegex(ValueError, "transition"):
            self.compile()
        self.c["transition"] = "数年后"
        self.compile()

    def test_repeat(self):
        self.c.update(repeat_of="初见")
        with self.assertRaisesRegex(ValueError, "variation"):
            self.compile()
        self.c["variation"] = "换方向"
        notes = self.compile()[1]["warnings"]
        self.assertTrue(any(n["code"]=="repeat" and n["source_ms"]==10000 for n in notes))
        self.c["shots"][0]["events"][0]["action"] = "云影向左移。"
        self.assertFalse(any(n["code"]=="repeat" for n in self.compile()[1]["warnings"]))
        self.a.update(repeat_of="重逢", variation="回忆")
        with self.assertRaisesRegex(ValueError, "较早"):
            self.compile()

    def test_visual_only(self):
        self.plan["characters"]["乙"]["appearance"] = "随音乐起舞。"
        with self.assertRaisesRegex(ValueError, "声音指令"):
            self.compile()
        self.plan["characters"]["乙"]["appearance"] = "灯塔照亮了小路。"
        self.track["lrc"] = [dict(ms=12000, text="灯塔照亮了小路")]
        with self.assertRaisesRegex(ValueError, "复述"):
            self.compile()

    def test_bad_boundaries_and_limits(self):
        for t in (5000, 15000, 10000.0):
            self.c["start"] = t
            with self.assertRaises(ValueError):
                self.compile()
        self.c["start"] = 10000
        for cfg in (dict(allowed_ms=[4000]), dict(max_chars=5), dict(max_images=0)):
            with self.assertRaisesRegex(ValueError, "第 1 段"):
                self.compile(**cfg)

    def test_subdivision_restarts_local_clock(self):
        self.b["shots"].append(dict(self.b["shots"][0], start=2500,
                                    events=[dict(ms=3750, action="云层变薄。")]))
        files, report = self.compile(max_shots=1)
        self.assertEqual([p["start_ms"] for p in report["parts"]], [0,5000,7500,10000])
        self.assertIn("0–1.25 秒", files["视频提示词-003.txt"])

    def test_full_export(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            audio, plan, out = root/"test.wav", root/"mv.json", root/"out"
            with wave.open(str(audio),"wb") as src:
                src.setparams((1,2,8000,0,"NONE",""))
                src.writeframes(b"\0\0" * (181*8000+9))
            info = full_mv.initialize(audio,root)
            self.assertEqual(info["duration_ms"],181001)
            self.plan["title"] = "</script><i>"
            direct.save(plan,self.plan)
            row = dict(ms=4600, end_ms=5100, text="晚霞")
            review = dict(info, cues=[row], status="unverified")
            direct.save(root/"lyrics-review.json",review)
            before = set(root.iterdir())
            report = full_mv.run(audio,root,plan)
            self.assertEqual(set(root.iterdir()),before)
            self.assertEqual(report,full_mv.run(audio,root,plan,out=out,player=True))
            self.assertEqual(report["parts"][-1]["end_ms"],181001)
            with wave.open(str(out/"配乐.wav"),"rb") as src:
                self.assertEqual(src.getnframes(),181*8000+9)
            self.assertIn("00:00:04,600 --> 00:00:05,100",(out/"歌词字幕.srt").read_text(encoding="utf8"))
            self.assertNotIn("</script><i>",(out/"分镜试听.html").read_text(encoding="utf8"))
            with (out/"分段时间表.csv").open(encoding="utf-8-sig") as f:
                self.assertEqual(list(csv.reader(f))[-1][2],"00:03:01,001")
            with self.assertRaisesRegex(ValueError,"新"):
                full_mv.run(audio,root,plan,out=out)
            row["end_ms"] = 181002
            direct.save(root/"lyrics-review.json",review)
            with self.assertRaisesRegex(ValueError,"字幕越界"):
                full_mv.run(audio,root,plan,out=root/"bad")
            self.assertFalse((root/"bad").exists())
            audio.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"摘要"):
                full_mv.run(audio,root,plan)
