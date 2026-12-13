"""Synthetic offset and rejection checks for the cartoon mouth proxy."""
import array
from pathlib import Path
import random
import sys
import tempfile
import unittest
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/music-storyboard/scripts"))
import vocal_review


def mouth(opened,bottom=23):
    pixels = bytearray([226,196,184])*1600
    for y in range(bottom-(8 if opened else 1),bottom):
        for x in range(13,27):
            i = (40*y+x)*3
            pixels[i:i+3] = bytes([156,92,78])
    return bytes(pixels)


class VocalReview(unittest.TestCase):
    def test_known_audio_delay(self):
        rng = random.Random(77)
        states = [rng.randrange(2) for _ in range(50) for j in range(3)]
        fps = 25
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"dry.wav"
            with wave.open(str(path),"wb") as wav:
                wav.setparams((1,2,8000,0,"NONE",""))
                samples = array.array("h",[v for x in states for v in ([16000*x,-16000*x]*160)])
                if sys.byteorder!="little":
                    samples.byteswap()
                wav.writeframes(samples.tobytes())
            audio = vocal_review.activity(path,fps,len(states))
            for delay in (4,0,-3):
                curve = [vocal_review.opening(mouth(states[i-delay] if 0<=i-delay<len(states) else 0))
                         for i in range(len(states))]
                result = vocal_review.diagnose(curve,audio,fps,0)
                self.assertEqual(result["lag"]["lag_frames"],delay)
            with self.assertRaisesRegex(ValueError,"时长"):
                vocal_review.activity(path,fps,60)

    def test_static_clipped_and_occluded(self):
        self.assertIsNone(vocal_review.opening(mouth(True,40)))
        self.assertIsNone(vocal_review.opening(bytes(4800)))
        for x in (0.,None):
            report = vocal_review.diagnose([x]*80,[1.,.1]*40,24,42)
            self.assertEqual(report["lag"]["status"],"insufficient")
            self.assertEqual(report["flags"][0]["start_frame"],42)
            self.assertEqual(report["flags"][0]["end_frame"],122)
        result = vocal_review.diagnose([0.]*5+[1.]*10,[1.]*5+[0.]*10,24,100)
        self.assertEqual([x["start_frame"] for x in result["flags"]],[100,105])

    def test_periodic_ambiguity(self):
        curve = [0.,0.,1.,1.]*35
        result = vocal_review.lag_hint(curve,curve,24)
        self.assertEqual(result["status"],"uncertain")
        self.assertNotIn("lag_ms",result)


if __name__=="__main__":
    unittest.main()
