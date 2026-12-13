"""Resolve performance takes against the chosen music, before allocating B-roll."""
import array
import math
import subprocess
import sys

from mix_video import probe


def envelope(path):
    raw = subprocess.check_output(["ffmpeg","-v","error","-nostdin","-i",str(path),
        "-map","0:a:0","-vn","-ar","8000","-ac","1","-f","s16le","pipe:1"])
    pcm = array.array("h",raw)
    if sys.byteorder != "little":
        pcm.byteswap()
    return [math.log1p(math.sqrt(sum(x*x for x in pcm[i:i+80])/80)/64)
            for i in range(0,len(pcm)-79,80)]


def correlation(x,y):
    n = len(x)
    a,b = sum(x)/n,sum(y)/n
    xx = sum((v-a)**2 for v in x)
    yy = sum((v-b)**2 for v in y)
    if min(xx,yy) < .0025*n:
        return 0.
    return sum((v-a)*(w-b) for v,w in zip(x,y))/math.sqrt(xx*yy)


def estimate(music,path,near):
    """Search ±3 s around an approximate video in-point, on a 10 ms grid."""
    streams = probe(path)["streams"]
    video = next(s for s in streams if s["codec_type"]=="video"
                 and not s.get("disposition",{}).get("attached_pic"))
    audio = next((s for s in streams if s["codec_type"]=="audio"),None)
    if not audio:
        raise ValueError(f"{path.name} 没有参考声轨，请标明 offset_ms")
    delta = round(100*(float(audio.get("start_time",0))-float(video.get("start_time",0))))
    take = envelope(path)
    center = round(near/10)-delta
    scores = []
    for lag in range(center-300,center+301):
        a,b = max(0,-lag),min(len(music),len(take)-lag)
        if b-a < max(150,min(len(music),len(take))*.55):
            continue
        step = max(1,(b-a)//1200)
        scores.append((correlation(music[a:b:step],take[a+lag:b+lag:step]),lag))
    if not scores:
        raise ValueError("对时可用片段不足，请提供已核对的 offset_ms")
    best,lag = max(scores)
    other = max((v for v,i in scores if abs(i-lag)>=8),default=0)
    if best<.70 or best-other<.055:
        raise ValueError(f"{path.name} 对时不可靠或存在重复段，请核对后指定 offset_ms")
    # Reject divided takes and time-stretch. Never retime a singer in secret.
    a,b = max(0,-lag),min(len(music),len(take)-lag)
    if b-a >= 400:
        for offset in (a,b-180):
            x = music[offset:offset+180]
            y = take[offset+lag:offset+lag+180]
            if max(x)-min(x)>.4 and correlation(x,y)<.48:
                raise ValueError("首尾声轨不一致，请分段校时或检查版本")
    return dict(offset_ms=(lag+delta)*10,correlation=round(best,4),method="audio")


def resolve(items, paths, wav, duration, fps, frames, manual):
    """Singer ranges are exclusive. A range may span several explicit cuts."""
    if not isinstance(items,list):
        raise ValueError("singers 应为数组")
    total = frames[-1]
    music = None
    sync = {}
    edges = set(frames)
    occupied = []
    for row in items:
        if not isinstance(row,dict) or set(row)-{"id","offset_ms","near_ms","ranges","file"}:
            raise ValueError("请检查歌手镜头字段")
        idx = row.get("id")
        if type(idx) is not int or not 1<=idx<=len(paths) or idx in sync:
            raise ValueError("歌手素材编号错误或重复")
        if row.get("file",paths[idx-1].name)!=paths[idx-1].name:
            raise ValueError("歌手素材文件名与编号不符")
        if "offset_ms" in row:
            if type(row["offset_ms"]) is not int or "near_ms" in row:
                raise ValueError("只指定整数 offset_ms 或 near_ms 之一")
            info = dict(offset_ms=row["offset_ms"],method="manual")
        else:
            near = row.get("near_ms",0)
            if type(near) is not int:
                raise ValueError("near_ms 应为整数")
            if music is None:
                music = envelope(wav)
            info = estimate(music,paths[idx-1],near)
        info["ranges"] = []
        sync[idx] = info
        ranges = row.get("ranges",[[0,duration]])
        if not isinstance(ranges,list) or not ranges:
            raise ValueError("歌手时间段不能为空")
        for pair in ranges:
            if (not isinstance(pair,list) or len(pair)!=2 or any(type(n) is not int for n in pair)
                    or not 0<=pair[0]<pair[1]<=duration):
                raise ValueError("歌手范围使用成片内的起止毫秒")
            a,b = (round(t*fps/1000) for t in pair)
            if a>=b or b>total or any(x<b and a<y for x,y in occupied):
                raise ValueError("歌手镜头重叠或不足一帧")
            if manual and not {a,b}<=edges:
                raise ValueError("手动切点缺少歌手镜头边界，请核对 --cuts")
            if not manual:
                edges = {t for t in edges if t<=a or t>=b}
                edges.update((a,b))
            info["ranges"].append([a,b])
            occupied.append((a,b))
    return sorted(edges),sync
