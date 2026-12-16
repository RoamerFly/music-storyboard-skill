"""Inspect a reference MV locally. Numbers describe screen motion, not intent."""
import subprocess

from mix_video import video_info


def dependencies():
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        raise ValueError("MV 拆镜需要 numpy 和 Pillow") from exc
    return np, Image


def boundaries(deltas, threshold=32):
    """Reject sustained camera movement; keep short inserts and edge shots."""
    np, _ = dependencies()
    if not 0 < threshold <= 255:
        raise ValueError("切镜阈值应在 0 到 255 之间")
    hits = []
    for i, value in enumerate(deltas):
        if value < threshold:
            continue
        neighbors = deltas[max(0,i-4):i] + deltas[i+1:i+5]
        if neighbors and value < 2.2 * np.median(neighbors):
            continue
        if hits and i+1-hits[-1] <= 2:
            if value > deltas[hits[-1]-1]:
                hits[-1] = i+1
        else:
            hits.append(i+1)
    return hits


def movement(frames, first, end, fps):
    """Block matching on textured parts. Infer a pan only on broad agreement."""
    np, _ = dependencies()
    shifts = []
    step = max(1, fps//10)
    for i in range(first, end-step, step):
        a, b = frames[i], frames[i+step]
        for y in (6, 19, 31):
            for x in (8, 36, 64, 92):
                patch = a[y:y+12,x:x+12]
                if patch.std() < 10:
                    continue
                area = b[y-5:y+17,x-5:x+17]
                windows = np.lib.stride_tricks.sliding_window_view(area,(12,12))
                err = np.abs(windows-patch).mean(axis=(2,3))
                dy, dx = np.unravel_index(err.argmin(),err.shape)
                if err[dy,dx] < 20 and err[dy,dx]+1 < err[5,5]:
                    shifts.append((int(dx)-5,int(dy)-5))
                elif err[5,5] < 15:
                    shifts.append((0,0))
    if len(shifts)<6:
        return {"hint":"待看关键帧","blocks":len(shifts)}
    mid = np.median(shifts,axis=0)
    agree = float((np.linalg.norm(np.asarray(shifts)-mid,axis=1)<1.5).mean())
    dx,dy = mid
    if agree < .6:
        hint = "局部运动或复杂运镜"
    elif max(abs(dx),abs(dy)) < .8:
        hint = "背景相对稳定"
    elif abs(dx) >= abs(dy):
        hint = "画面整体左移，可能右摇" if dx<0 else "画面整体右移，可能左摇"
    else:
        hint = "画面整体上移，可能下摇" if dy<0 else "画面整体下移，可能上摇"
    return dict(hint=hint,blocks=len(shifts),agreement=round(agree,3),
                dx=float(dx),dy=float(dy),step_frames=step)


def inspect(video, folder, start, length, fps, cuts=None, threshold=32):
    np, Image = dependencies()
    src = video_info(video,1)
    count = (length*fps+500)//1000
    if count < 1 or start < 0 or start+length > src["duration_ms"]+1:
        raise ValueError("MV 参考区间越界")
    folder.mkdir()
    # Decode once. Hold only downsampled luma and a local, seekable preview.
    proxy = folder/"reference.mp4"
    scale = "scale=480:480:force_original_aspect_ratio=decrease:force_divisible_by=2"
    subprocess.run(["ffmpeg","-nostdin","-v","error","-n","-ss",str(start/1000),
        "-i",str(video),"-map",f"0:{src['stream']}","-an","-map_metadata","-1",
        "-vf",f"setpts=PTS-STARTPTS,fps={fps}:round=near,{scale},setsar=1,format=yuv420p",
        "-frames:v",str(count),"-c:v","libx264","-preset","veryfast","-crf","15",str(proxy)],check=True)
    raw = subprocess.check_output(["ffmpeg","-v","error","-i",str(proxy),
        "-vf","scale=112:64:flags=area,format=gray","-f","rawvideo","-"])
    frames = np.frombuffer(raw,dtype=np.uint8).reshape(-1,64,112)
    if len(frames)!=count:
        raise ValueError(f"参考画面不足，预期 {count} 帧，取得 {len(frames)} 帧")
    # Exclude common watermark and karaoke bands from cut scores.
    gray = frames[:,5:54,:].astype(np.int16)
    deltas = [round(float(np.abs(b[:41,4:-4]-a[:41,4:-4]).mean()),3)
              for a,b in zip(gray,gray[1:])]
    auto = boundaries(deltas,threshold)
    used = auto if cuts is None else cuts
    if (not isinstance(used,list) or any(type(c)!=int or not 0<c<count for c in used)
            or sorted(set(used))!=used):
        raise ValueError("cut_frames 仅填递增的片内切点，不含首尾")
    shots, wanted = [], {}
    for i,(a,z) in enumerate(zip([0]+used,used+[count]),1):
        peak = max(range(a+1,z),key=lambda j:deltas[j-1],default=a)
        keys = sorted({a,(a+z)//2,peak,z-1})
        for k in keys:
            wanted[k] = f"{i:04}-{k:06}.jpg"
        shots.append(dict(id=i,first=a,end=z,start_ms=round(a*1000/fps),
            end_ms=length if z==count else round(z*1000/fps),
            cut_delta=deltas[a-1] if a else None,peak_frame=peak,
            motion=movement(gray,a,z,fps),keys=[wanted[k] for k in keys]))
    meta = video_info(proxy,1)
    w,h = meta["width"],meta["height"]
    with subprocess.Popen(["ffmpeg","-v","error","-i",str(proxy),"-pix_fmt","rgb24",
                           "-f","rawvideo","-"],stdout=subprocess.PIPE) as proc:
        try:
            for k in range(count):
                data = proc.stdout.read(w*h*3)
                if len(data)!=w*h*3:
                    raise ValueError("关键帧解码不足")
                if k in wanted:
                    Image.frombytes("RGB",(w,h),data).save(folder/wanted[k],quality=91)
            if proc.wait():
                raise ValueError("关键帧解码失败")
        finally:
            if proc.poll() is None:
                proc.kill()
    return dict(start_ms=start,duration_ms=length,fps=fps,frames=count,
                auto_cuts=auto,cut_frames=used,shots=shots)
