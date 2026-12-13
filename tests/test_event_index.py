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


if __name__=="__main__":
    unittest.main()
