"""Match allowed footage spans to cuts, respecting independent action anchors."""
from mix_video import measure
import continuity
from subtitles import normalized


def tags(row):
    values = row.get("tags", [])
    if not isinstance(values,list) or any(not isinstance(t,str) or not normalized(t) for t in values):
        raise ValueError("tags 应为非空词语组成的数组")
    return list(dict.fromkeys(map(normalized,values)))


def checked(guide, sources, duration):
    if not isinstance(guide,dict) or set(guide)-{"clips","themes","anchors"}:
        raise ValueError("剪辑说明仅支持 clips、themes 和 anchors")
    clips, themes, anchors = [], [], []
    for field, allowed in (("clips",{"id","file","in_ms","out_ms","tags"}),
                           ("themes",{"ms","end_ms","tags"}),("anchors",{"ms","id","event_ms"})):
        rows = guide.get(field, [])
        if not isinstance(rows,list) or (field == "clips" and field in guide and not rows):
            raise ValueError(f"检查 {field} 数组，不可清空可用素材")
        for row in rows:
            if not isinstance(row,dict) or set(row)-allowed:
                raise ValueError(f"检查 {field} 字段")
            if any(type(v) is not int for k,v in row.items() if k not in ("tags","file")):
                raise ValueError("编号和时间必须为整数")
            idx = row.get("id",0)
            if field != "themes":
                if not 1 <= idx <= len(sources):
                    raise ValueError("素材编号从 1 开始，不能超出输入列表")
                source = sources[idx-1]
            if field == "clips":
                a,b = row.get("in_ms",0), row.get("out_ms",source["duration_ms"])
                if not 0 <= a < b <= source["duration_ms"] or row.get("file",source["file"]) != source["file"]:
                    raise ValueError("素材范围越界或文件名与编号不符")
                clips.append((idx,a,b,tags(row)))
            else:
                a = row.get("ms",-1)
                if not 0 <= a < duration:
                    raise ValueError("目标时刻必须在成片内")
                if field == "anchors":
                    if not 0 <= row.get("event_ms",-1) < source["duration_ms"]:
                        raise ValueError("动作时刻必须在素材内")
                    anchors.append(row)
                else:
                    b = row.get("end_ms",duration)
                    if not a < b <= duration or not tags(row):
                        raise ValueError("检查主题范围和标签")
                    themes.append((a,b,tags(row)))
    if not clips:
        clips = [(s["id"],0,s["duration_ms"],[]) for s in sources]
    return clips,themes,anchors


def words_for(a,b,rows,themes):
    weighted = []
    for x,y,terms in themes:
        share = min(y,b)-max(x,a)
        if share > 0:
            weighted.extend((t,2*share/(b-a)) for t in terms)
    for x,y,line in rows:
        share = min(y,b)-max(x,a)
        if share > 0:
            weighted.append((normalized(line),share/(b-a)))
    return weighted


def schedule(first,last,fps,anchors,sync,retime):
    targets = sorted([r for r in anchors if first<=round(r["ms"]*fps/1000)<last],key=lambda r:r["ms"])
    singer = next((idx for idx,take in sync.items()
                   if any(x<=first and last<=y for x,y in take["ranges"])),None)
    force = (singer,first*1000/fps+sync[singer]["offset_ms"]) if singer else None
    speed = 1.
    if retime and not singer and len(targets)>=2:
        x,y = targets[0],targets[-1]
        gap = round(y["ms"]*fps/1000)-round(x["ms"]*fps/1000)
        if gap>0:
            speed = (y["event_ms"]-x["event_ms"])*fps/(1000*gap)
            if not .5-1e-8<=speed<=2+1e-8:
                raise ValueError("双锚点速度超出 0.5–2 倍，请调整镜头边界")
    for r in targets:
        start = r["event_ms"]-(round(r["ms"]*fps/1000)-first)*1000/fps*speed
        if force and (force[0]!=r["id"] or abs(force[1]-start)>500/fps*speed):
            raise ValueError("同一镜头的动作定位冲突，请调整切点")
        if not force:
            force = (r["id"],start)
    return targets,singer,force,speed


def plan(frames, fps, score, guide, sources, profiles, rows, semantic, allow_reuse, sync=None,
         detected=(),retime=False,tracks=None):
    sync = sync or {}
    duration = score["duration_ms"]
    clips,themes,anchors = checked(guide,sources,duration)
    # Preserve sub-millisecond frame positions from measured events until rendering.
    anchors.extend(detected)
    if semantic and (not (themes or rows) or not any(t for _,_,_,t in clips)):
        raise ValueError("语义选镜需要素材标签和时间歌词或分段主题，请先看抽帧并填写 --guide")
    if themes and not semantic:
        raise ValueError("节奏和鼓点模式不使用 themes，请移除或选 hybrid")
    if any(round(r["ms"]*fps/1000) >= frames[-1] for r in anchors):
        raise ValueError("动作锚点超出最后一个可见帧")
    # Protect later mandatory events from being consumed by early unrestricted shots.
    reserved = []
    plans = {}
    for first,last in zip(frames,frames[1:]):
        plans[first] = schedule(first,last,fps,anchors,sync,retime)
        _,_,force,speed = plans[first]
        if force:
            idx,start = force
            reserved.append((first,idx,start,start+(last-first)*1000/fps*speed))
    beam = [(0,[])]
    for first,last in zip(frames,frames[1:]):
        a,b = first*1000/fps,last*1000/fps
        targets,singer,force,speed = plans[first]
        length = (b-a)*speed
        words = words_for(a,b,rows,themes) if semantic else []
        levels = score["rms_250ms"][int(a//250):int((b-1)//250)+1]
        energy = sum(levels)/max(1,len(levels))
        options = []
        for idx,low,high,labels in clips:
            if idx in sync and idx!=singer:
                continue
            if force and idx!=force[0]:
                continue
            limit = high-length
            if limit < low-1e-6:
                continue
            matches = {t:max((v for w,v in words if t in w),default=0) for t in labels}
            matched = [k for k,v in matches.items() if v]
            relevance = max(matches.values(),default=0)
            if force:
                starts = [force[1]]
            else:
                step = max(100,round((limit-low)/60))
                starts = list(range(low, int(limit)+1,step))+[limit]
                # Include exact adjacent boundaries for tightly packed footage.
                starts.extend(low+j*length for j in range(1,min(60,int((high-low)/length))))
                for _,who,x,y in reserved:
                    if who==idx:
                        starts.extend([x-length,y])
                for previous in beam[0][1]:
                    if previous["id"]==idx:
                        starts.extend([previous["out_ms"],previous["in_ms"]-length])
            for begin in sorted(set(round(v,6) for v in starts)):
                if begin < low-1e-5 or begin > limit+1e-5:
                    continue
                begin = max(low,begin)
                if not allow_reuse and any(who==idx and later>first and x<begin+length-1e-4
                                           and begin<y-1e-4 for later,who,x,y in reserved):
                    continue
                motion,black,jumps = measure(profiles[idx],begin,begin+length)
                quality = 6*relevance -abs(energy-motion) -3*black -.65*jumps
                options.append((quality,idx,begin,matched,motion))
        expanded = []
        for value,chosen in beam:
            by_id = {}
            for item in chosen:
                by_id.setdefault(item["id"],[]).append(item)
            pool = []
            for quality,idx,begin,matched,motion in options:
                past = by_id.get(idx,[])
                reused = any(s["in_ms"] < begin+length-1e-4 and begin < s["out_ms"]-1e-4 for s in past)
                if reused and not allow_reuse:
                    continue
                penalty = (1.7 if chosen and chosen[-1]["id"]==idx else 0)+len(past)*.15+reused*3
                if tracks and chosen:
                    penalty += continuity.seam(tracks,chosen[-1],idx,begin,speed)["penalty"]
                pool.append((value+quality-penalty,idx,begin,matched,motion,reused))
            # Retain diverse alternatives, not dozens of nearly identical in-points.
            # Preserve edge-aligned edits so a mid-clip best score cannot needlessly
            # split the remaining footage into two unusably short fragments.
            edges = {}
            for _,idx,begin,*_ in pool:
                left,right = edges.get(idx,(begin,begin))
                edges[idx] = min(left,begin),max(right,begin)
            kept = {}
            for gain,idx,begin,matched,motion,reused in sorted(pool,key=lambda x:-x[0]):
                prior = kept.setdefault(idx,[])
                if begin in prior or (begin not in edges[idx] and (
                        len(prior)>=3 or any(abs(begin-p)<length*.8 for p in prior))):
                    continue
                prior.append(begin)
                shot = dict(id=idx,role="singer" if singer else "story",
                            file=sources[idx-1]["file"],start_frame=first,end_frame=last,
                            start_ms=round(a),end_ms=round(b),in_ms=round(begin,6),
                            out_ms=round(begin+length,6),matched=matched,anchors=targets,
                            reused=reused,motion=round(motion,3),energy=round(energy,3))
                if retime:
                    shot["speed"] = round(speed,9)
                if tracks and chosen:
                    shot["transition"] = continuity.seam(tracks,chosen[-1],idx,begin,speed)
                expanded.append((gain,chosen+[shot]))
        if not expanded:
            raise ValueError(f"第 {round(a)} ms 处无可用组合，请检查锚点、素材时长和允许范围，"
                             "可增加素材、调整切点或明确允许复用")
        beam = sorted(expanded,key=lambda item:-item[0])[:16]
    return beam[0][1]
