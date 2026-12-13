"""Small-block motion estimates for selecting adjacent shots, independent of song content."""
import math
import subprocess


def velocity(prev,cur):
    positions = range(0,16*10,16)
    def residual(dx,dy):
        return sum(abs(prev[(y+2*16)+x]-cur[y+(2+dy)*16+x+dx])
                   for y in positions for x in range(2,14))/120
    base = residual(0,0)
    if base<2:
        return (0,0,base)
    err,x,y = min((residual(x,y),x,y) for x in range(-2,3) for y in range(-2,3))
    if err>=base*.8:
        return (0,0,base)
    return (x,y,base)


def track(path,stream):
    cmd = ["ffmpeg","-v","error","-nostdin","-i",str(path),"-map",f"0:{stream}",
           "-vf","setpts=PTS-STARTPTS,fps=5:round=up,scale=16:14,format=gray","-an","-f","rawvideo","pipe:1"]
    raw = subprocess.check_output(cmd)
    if not raw or len(raw)%224:
        raise ValueError("运动索引解码失败")
    result = []
    for i in range(0,len(raw),224):
        current = raw[i:i+224]
        result.append((*velocity(raw[max(0,i-224):i] if i else current,current),sum(current)/224))
    return result


def seam(tracks,previous,idx,begin,speed=1.):
    def at(i,ms):
        rows = tracks[i]
        return rows[min(len(rows)-1,max(0,round(ms/200)))]
    x,y,m,l = at(previous["id"],previous["out_ms"]-110)
    a,b,n,k = at(idx,begin+160)
    reverse = x*a+y*b<0
    light = abs(l-k)
    jump = abs(m*previous.get("speed",1)-n*speed)
    return dict(reversal=reverse,brightness_delta=round(light,2),motion_delta=round(jump,2),
                penalty=round(.6*reverse+min(1,math.hypot(x-a,y-b)/5)+min(1,light/140+jump/45),4),
                review=reverse or light>85 or jump>35)
