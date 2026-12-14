"""Relative level changes in score.py's 250 ms envelope, independent of genre or mood."""
from math import log10
from statistics import median


def long_trends(levels, typical):
    """Find sustained changes in one-second medians, ignoring flat runs and steps."""
    seconds = [median(levels[i:i+4]) for i in range(0,len(levels)-3,4)]
    trends = []
    i = 0
    while i < len(seconds)-1:
        sign = 1 if seconds[i+1]>seconds[i] else -1
        j = i
        while j+1<len(seconds) and sign*(seconds[j+1]-seconds[j]) > typical*.025:
            j += 1
        if j-i >= 3:
            floor = typical*.05
            db = 20*log10(max(seconds[j],floor)/max(seconds[i],floor))
            largest = max(abs(seconds[k+1]-seconds[k]) for k in range(i,j))
            if abs(db)>=6 and largest <= .55*abs(seconds[j]-seconds[i]):
                trends.append(dict(kind="build" if sign>0 else "fade", start_ms=i*1000,
                                   end_ms=(j+1)*1000, relative_db=round(db,1)))
        i = max(j,i+1)
    return trends


def analyze(track):
    levels = track.get("rms_250ms", [])
    duration = track["duration_ms"]
    result = dict(window_ms=250, status="unavailable", spans=[], changes=[], trends=[])
    if not levels:
        return result
    # Ignore a partial tail for comparisons. It can be very short.
    levels = levels[:duration//250]
    peak = max(levels, default=0)
    if not peak and max(track["rms_250ms"]) > 0:
        return dict(result, status="short")
    if not peak:
        return dict(result, status="silent")
    active = [x for x in levels if x >= peak*.08]
    if len(levels) < 6:
        return dict(result, status="short")
    if len(active)*3 < len(levels):
        return dict(result, status="sparse")
    typical = median(active)
    result.update(status="measured", reference=typical, trends=long_trends(levels,typical))

    def band(x):
        if x <= typical*.12:
            return "quiet"
        if x <= typical*.78:
            return "softer"
        if x >= typical*1.25:
            return "stronger"
        return None

    start = 0
    for end in range(1, len(levels)+1):
        label = band(levels[start])
        if end < len(levels) and band(levels[end]) == label:
            continue
        if label and end-start >= 2:
            result["spans"].append(dict(kind=label, start_ms=start*250, end_ms=end*250))
        start = end

    # A single sharp attack should not turn an otherwise even section into a rise.
    candidates = []
    for i in range(3, len(levels)-2):
        left = median(levels[i-3:i])
        right = median(levels[i:i+3])
        floor = typical*.05
        contrast = 20*log10(max(right, floor)/max(left, floor))
        if abs(contrast) >= 3.5 and max(left, right) >= typical*.65:
            # Alternating pulses can flip 3-bin medians. Each middle bin
            # must support its median, so the two supporting bins are adjacent.
            mid = (left+right)/2
            if (levels[i-2]-mid)*(left-mid)<=0 or (levels[i+1]-mid)*(right-mid)<=0:
                continue
            # Prefer a boundary coincident with a real local step over its neighbours.
            step = (levels[i]-levels[i-1]) * (1 if contrast > 0 else -1)
            if step > 0:
                candidates.append((abs(contrast), step, i, contrast))
    # Keep opposite edges of a brief pause but avoid duplicate reports on one ramp.
    changes = result["changes"]
    for _, _, i, contrast in sorted(candidates, reverse=True):
        kind = "rise" if contrast > 0 else "fall"
        if not any(c["kind"] == kind and abs(c["ms"]-250*i)<1000 for c in changes):
            changes.append(dict(kind=kind, ms=i*250, relative_db=round(contrast, 1)))
    changes.sort(key=lambda c:c["ms"])
    return result
