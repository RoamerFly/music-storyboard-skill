"""Original illustrated performance test. Uses authored vowels, not neural inference."""
import array
import json
import math
from pathlib import Path
import random
import subprocess
import sys
import wave


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"build"/"stage"
RATE = 24000
TAU = math.tau
NOTES = [(.32,.56,57,"oo"),(.92,.35,60,"ah"),(1.39,.38,62,"ah"),(1.82,.98,64,"oh"),
         (4.8,.45,64,"oh"),(5.35,.30,67,"ah"),(5.72,.72,64,"ee"),(6.57,1.18,60,"oo")]


def amplitude(t,length):
    return max(0,min(1,t*18,(length-t)*8))*(.87+.13*math.sin(t*10))


def song(path, dry=None):
    mix = [0.]*(RATE*8)
    for start,length,n,vowel in NOTES:
        f = 440*2**((n-69)/12)
        formants = {"oo":(335,880),"ah":(800,1220),"oh":(520,960),"ee":(315,2220)}[vowel]
        coeff = [(.7/i + sum(math.exp(-((f*i-p)/160)**2) for p in formants))/i**.5 for i in range(1,14)]
        for j in range(round(length*RATE)):
            t = j/RATE
            phase = TAU*f*t-.24*math.cos(TAU*5*t)
            tone = sum(c*math.sin(phase*i) for i,c in enumerate(coeff,1))
            mix[round(start*RATE)+j] += tone*.21*amplitude(t,length)
    if dry:
        save_audio(dry,mix)
    for bar,chord in enumerate([(45,52,60,64),(41,48,57,60),(43,50,59,62),(48,55,60,64)]):
        for beat in range(8):
            start = RATE*(2*bar)+beat*RATE//4
            hz = 440*2**((chord[[0,2,1,3,1,2,3,2][beat]]-69)/12)
            for j in range(min(RATE,len(mix)-start)):
                t = j/RATE
                mix[start+j] += min(1,150*t)*(1-t)*(.12*math.sin(TAU*hz*t)*math.exp(-3*t)+
                        (.18 if beat%2==0 else 0)*math.sin(TAU*(54*t+1-math.exp(-40*t)))*math.exp(-12*t))
    save_audio(path,mix)


def save_audio(path,mix):
    pcm = array.array("h",[round(v*30000) for v in mix])
    if sys.byteorder!="little":
        pcm.byteswap()
    with wave.open(str(path),"wb") as f:
        f.setparams((1,2,RATE,0,"NONE",""))
        f.writeframes(pcm.tobytes())


def scene(t,stage):
    from PIL import Image, ImageDraw
    im = Image.new("RGB",(960,540))
    d = ImageDraw.Draw(im,"RGBA")
    for i in range(540):
        d.line((0,i,960,i),fill=(25+i//6,20+i//16,66+i//10))
    rng = random.Random(7)
    for i in range(74):
        x,y = rng.randrange(960),rng.randrange(560)
        r = rng.choice((1,2,3,8,17))
        d.ellipse((x-r,y-r,x+r,y+r),fill=(255,192,129,int((125+80*math.sin(t*2+i))/max(1,r/3))))
    for j in range(4):
        x = j*280+65
        z = x+math.sin(t+j)*220
        d.polygon([(x-4,0),(x+4,0),(z+138,540),(z-138,540)],fill=(255,191,142,17))
    dark,skin,orange,light = "#211931","#ffb480","#ff7459","#ffe2a2"
    if not stage:
        # A spinning record for the instrumental bridge.
        d.ellipse((258,48,702,492),fill=dark,outline=light,width=4)
        for r in range(100,215,8):
            d.arc((480-r,270-r,480+r,270+r),t*80+r,t*80+r+210,fill="#5b405e",width=2)
        d.ellipse((391,181,569,359),fill=orange)
        x,y = 480+62*math.cos(t*3),270+62*math.sin(t*3)
        d.ellipse((x-9,y-9,x+9,y+9),fill=light)
        d.ellipse((471,261,489,279),fill=dark)
        d.line([(750,86),(716,313),(612,385)],fill=light,width=12)
        d.line([(630,374),(598,399)],fill=dark,width=30)
        return im
    x,y = round(486+24*math.sin(t*2)),round(253+7*math.cos(t*4))
    def oval(u,v,w,h,c):
        d.ellipse((x+u-w,y+v-h,x+u+w,y+v+h),fill=c)
    # Curly silhouette with a gold rim.
    for i in range(16):
        a = i*TAU/16
        oval(round(136*math.cos(a)),round(131*math.sin(a))-20,66,69,orange)
    for i in range(16):
        a = i*TAU/16
        oval(round(132*math.cos(a)),round(127*math.sin(a))-18,66,69,dark)
    oval(0,292,213,132,dark)
    d.rounded_rectangle((x-42,y+81,x+42,y+193),radius=34,fill=skin)
    oval(0,12,116,125,skin)
    for sign in (-1,1):
        oval(sign*114,24,21,30,skin)
        oval(sign*121,70,12,22,light)
        for j in range(3):
            oval(sign*(58+10*j),50,2,2,"#c15b51")
        center=x+sign*48
        d.arc((center-20,y-15,center+20,y+18),5,175,fill=dark,width=5)
        d.arc((center-22,y-38,center+22,y-12),195,335,fill=dark,width=5)
    for i in range(-3,4):
        oval(34*i,round(-111+4*i*i),32,42,dark)
    d.line([(x,y+15),(x-7,y+37),(x+3,y+40)],fill="#c96356",width=3)
    width,height = 19,2
    for start,length,_,vowel in NOTES:
        if start<=t<start+length:
            openness = amplitude(t-start,length)
            width = {"oo":12,"ee":26,"ah":23,"oh":18}[vowel]
            height += round({"oo":16,"ee":9,"ah":24,"oh":21}[vowel]*openness)
    oval(0,73,width,height,dark)
    if height>9:
        oval(0,73+height//2,width//2,height//4,orange)
    for i in range(3):
        oval(0,220+i*27,5,5,light)
    d.line((651,382,749,540),fill=dark,width=17)
    d.rounded_rectangle((605,290,682,415),radius=34,fill=light,outline=dark,width=6)
    for j in range(6):
        d.rounded_rectangle((617,317+12*j,670,323+12*j),radius=3,fill=dark)
    return im


def main():
    OUT.mkdir(exist_ok=True,parents=True)
    music = OUT/"studio.wav"
    song(music)
    for filename,stage in [("take.mp4",True),("bridge.mp4",False)]:
        cmd = ["ffmpeg","-y","-v","error","-f","rawvideo","-s","960x540","-pix_fmt","rgb24",
               "-r","25","-i","pipe:0"]
        if stage:
            cmd += ["-i",str(music),"-af","adelay=400:all=1,volume=0.55","-c:a","aac"]
        with subprocess.Popen(cmd+["-c:v","libx264","-pix_fmt","yuv420p",str(OUT/filename)],
                              stdin=subprocess.PIPE) as p:
            for i in range(210 if stage else 50):
                p.stdin.write(scene(i/25-(.4 if stage else 0),stage).tobytes())
            p.stdin.close()
            if p.wait():
                raise RuntimeError("Demo encoding failed")
    guide = OUT/"guide.json"
    guide.write_text(json.dumps({"singers":[{"id":1,"ranges":[[0,3000],[5000,8000]]}]}))
    subprocess.run([sys.executable,str(ROOT/"skills/music-storyboard/scripts/montage.py"),
                    str(music),str(OUT/"take.mp4"),str(OUT/"bridge.mp4"),"--full",
                    "--size","960x540","--fps","25","--guide",str(guide),
                    "--cuts","3000,5000","--out",str(OUT/"concert")],check=True)


if __name__=="__main__":
    main()
