"""Offline pilot: compare 15 s energy windows with nearby phrase-start candidates.

Synthetic amplitude blocks represent a backing track. Independently specified
intervals represent vocal activity. The first comparison uses onsets only.
The second supplies both ends with a declared uncertainty. Neither tests ASR.
"""
import array
import itertools
import math
from pathlib import Path
import statistics
import sys
import tempfile
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/music-storyboard/scripts"))
from highlights import shortlist, phrase_candidate, phrase_intervals

# Times use 100 ms bins. Each row defines the quiet intervals between phrases
# indirectly via syllabic group durations, and a separate loudest window.
LENGTH = 150
TRACK = 230
CASES = {
    "late peak": (47, [(3, 28), (33, 68), (71, 102), (108, 139), (145, 180), (185, 217)]),
    "early peak": (20, [(5, 29), (33, 61), (70, 101), (108, 136), (145, 179), (185, 215)]),
    "already aligned": (30, [(5, 28), (32, 61), (70, 106), (110, 146), (151, 178), (184, 220)]),
    "long hold": (51, [(5, 24), (27, 55), (60, 111), (114, 157), (164, 206), (209, 226)]),
    "tempo change": (41, [(1, 26), (30, 72), (76, 115), (118, 149), (155, 174), (181, 215)]),
    "tight joins": (38, [(0, 32), (33, 69), (70, 112), (113, 149), (150, 181), (182, 222)]),
}


def baseline(path, peak):
    # Repeat the same 100 ms waveform at two gains to control the energy optimum.
    sine = [math.sin(math.tau * 220 * i / 16000) for i in range(1600)]
    power = []
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, 16000, 0, "NONE", ""))
        for i in range(TRACK):
            gain = 16000 if peak <= i < peak + LENGTH else 6500
            pcm = array.array("h", (round(gain * x) for x in sine))
            power.append(sum(x*x for x in pcm))
            if sys.byteorder != "little":
                pcm.byteswap()
            out.writeframesraw(pcm.tobytes())
    best = shortlist(path, LENGTH * 100, 1)[0]["start_ms"] // 100
    return best, power


def pick(best, power, onsets):
    def energy(start):
        return sum(power[start:start + LENGTH])

    # Allow up to 2 s of movement, with a 200 ms pickup. Retain the baseline
    # if no nearby start meets the energy budget.
    options = [t - 2 for t in onsets if 0 <= t - 2 <= TRACK - LENGTH
               and abs(t - 2 - best) <= 20 and energy(t - 2) >= energy(best) * 0.85]
    chosen = max(options, key=energy, default=best)
    return chosen, 10 * math.log10(energy(chosen) / energy(best))


def cuts(start, actual):
    return sum(any(a < edge < b for a, b in actual) for edge in (start, start + LENGTH))


def main():
    rows = {key: [] for key in ("energy", "aligned", "early 300 ms", "late 300 ms")}
    checked = {shift: [] for shift in (0, -3, 3)}
    with tempfile.TemporaryDirectory() as folder:
        for name, (peak, actual) in CASES.items():
            best, power = baseline(Path(folder)/"test.wav", peak)
            rows["energy"].append((cuts(best, actual), 0.0))
            for label, shift in (("aligned", 0), ("early 300 ms", -3), ("late 300 ms", 3)):
                selected, delta = pick(best, power, [a + shift for a, _ in actual])
                rows[label].append((cuts(selected, actual), delta))
                timing = phrase_intervals({
                    "coverage_start_ms":0, "coverage_end_ms":TRACK*100,
                    "uncertainty_ms":abs(shift)*100,
                    "phrases":[{"ms":max(0,a+shift)*100, "end_ms":min(TRACK,b+shift)*100}
                               for a,b in actual]})
                acc = list(itertools.accumulate(power, initial=0))
                result = phrase_candidate(acc, best, LENGTH, timing)
                if result["status"] == "candidate":
                    checked[shift].append(cuts(result["start_ms"]//100, actual))
            print(name, "cut edges:", [v[-1][0] for v in rows.values()])
    for name, results in rows.items():
        print(f"{name:14} cuts={sum(r[0] for r in results)}/{2*len(results)}"
              f" intact={sum(r[0]==0 for r in results)}/{len(results)}"
              f" mean_power_delta={statistics.mean(r[1] for r in results):.2f} dB")
    for shift, results in checked.items():
        edges = f"{sum(results)}/{2*len(results)}" if results else "n/a"
        print(f"both edges {shift*100:+} ms: suggested={len(results)}/{len(CASES)}"
              f" review={len(CASES)-len(results)} cut_edges={edges}")


if __name__ == "__main__":
    main()
