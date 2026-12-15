import csv
from fractions import Fraction
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/music-storyboard/scripts"))
import frame_table as ft


class FrameTable(unittest.TestCase):
    def test_accumulated_rounding(self):
        rows = ft.convert([("v",i*1010,(i+1)*1010,None) for i in range(100)],25)
        self.assertEqual(rows[-1][3],2525)
        self.assertEqual(rows[-1][-1],-25)
        self.assertEqual(sum(r[7] for r in rows),25)
        self.assertTrue(all(a[3]==b[2] for a,b in zip(rows,rows[1:])))
        self.assertLessEqual(max(abs(r[-2]) for r in rows),20)
        self.assertEqual(ft.frames(1020,Fraction(25)),26)

    def test_fractional_and_zero(self):
        rate = "30000/1001"
        self.assertEqual(ft.convert([("x",0,100100,101000)],rate)[0][3],3000)
        with self.assertRaises(ValueError):
            ft.convert([("x",0,10,1000)],24)
        with self.assertRaises(ValueError):
            ft.convert([("x",0,1000,1000)],0)

    def test_two_formats_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            path,out = Path(d)/"source.csv",Path(d)/"result.csv"
            path.write_text("文件,时间线起点,时间线终点,生成毫秒,从头保留毫秒,去掉尾部毫秒\n"
                            '视频提示词-02.txt,"00:00:00,000","00:00:05,000",10000,5000,5000\n',encoding="utf8")
            ft.export(path,out,["24","24/1","25","30"])
            with out.open(encoding="utf-8-sig") as f:
                rows = list(csv.reader(f))[1:]
            self.assertEqual([r[6] for r in rows],["120","125","150"])
            with self.assertRaises(FileExistsError):
                ft.export(path,out,["25"])
            path.write_text(path.read_text(encoding="utf8").replace("10000","9999"),encoding="utf8")
            with self.assertRaisesRegex(ValueError,"裁尾"):
                ft.read_schedule(path)
            path.write_text("文件,原曲起点,原曲终点,时长毫秒\n"
                            '视频提示词.txt,"00:00:00,000","00:00:01,000",1000\n',encoding="utf8")
            self.assertEqual(ft.read_schedule(path),[("视频提示词.txt",0,1000,None)])
            path.write_text(path.read_text(encoding="utf8").replace("00,000","00,001"),encoding="utf8")
            with self.assertRaisesRegex(ValueError,"不连续"):
                ft.read_schedule(path)
