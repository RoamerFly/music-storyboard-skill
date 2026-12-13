"""Create four original animated footage clips with Pillow, then run the local editor."""
import math
from pathlib import Path
import random
import subprocess
import sys

from PIL import Image, ImageDraw, ImageColor

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT/"build"/"coast"
W,H = 960,540
ink, gold, light = "#141c37","#ffc37c","#ffedb2"


def base(k):
    sky, horizon, sea, sun, y0 = [
        ("#7b6ba3","#ffc18e","#9b6179",700,330),
        ("#453e77","#ff9571","#624974",230,315),
        ("#243564","#ed7981","#403762",595,370),
        ("#101d43","#586597","#283a6c",340,295)][k]
    im = Image.new("RGB",(W,H))
    d = ImageDraw.Draw(im)
    def gradient(y1,y2,c1,c2):
        a,b = map(ImageColor.getrgb,(c1,c2))
        for y in range(y1,y2):
            u = (y-y1)/(y2-y1)
            d.line((0,y,W,y),fill=tuple(round(x*(1-u)+z*u) for x,z in zip(a,b)))
    gradient(0,y0,sky,horizon)
    gradient(y0,H,horizon,sea)
    rng = random.Random(815+k)
    d = ImageDraw.Draw(im,"RGBA")
    for _ in range(48*k):
        x,y = rng.randrange(W),rng.randrange(y0-80)
        d.line((x,y,x+1,y),fill=(255,244,185,rng.randint(65,200)))
    cy,r = [(228,74),(262,97),(311,65),(125,42)][k]
    for j in range(65,0,-1):
        t = r+j
        d.ellipse((sun-t,cy-t,sun+t,cy+t),fill=(255,189,90,2))
    d.ellipse((sun-r,cy-r,sun+r,cy+r),fill=light)
    for _ in range(23):
        x,y = rng.randrange(-40,W),rng.randrange(100,y0)
        size = rng.randrange(26,216)
        d.polygon([(x,y),(x+size*.3,y-size*.028),(x+size,y),(x+size*.4,y+2)],
                  fill=(255,180,158,45 if k==3 else 115))
    for j in range(2):
        ridge = [(x, y0-24-14*math.sin(x/68+j*5)-10*math.cos(.02*x+j)-rng.random()*3
                  -abs(x-sun)*(.07 if j==0 else .025)+j*17) for x in range(0,W+4,4)]
        d.polygon([*ridge,(W,y0),(0,y0)],fill=(35,41,83,90+75*j))
    for _ in range(120):
        x = rng.randrange(W)
        d.line((x,y0-3,x+2,y0-3),fill=(255,220,140,170))
    return im,sun,y0


def draw(k,bg,t):
    src,sun,y0 = bg
    im = src.copy()
    d = ImageDraw.Draw(im,"RGBA")
    rng = random.Random(43)
    for i in range(490):
        y = rng.uniform(y0,H)
        x = rng.uniform(0,W)+10*math.cos(t*1.5+i)
        width = rng.uniform(3,58)*(.7+.3*math.sin(i+2*t))
        d.line((x,y,x+width,y),fill=(235,206,193,52),width=2)
    for i in range(175):
        y = rng.uniform(y0,H)
        x = rng.gauss(sun,16+(y-y0)*.23)+16*math.sin(i+t*1.4)
        d.line((x,y,x+rng.uniform(3,37),y),fill=(255,229,158,round(100+80*math.cos(3*t+i))),width=2)
    for j in range(6):
        x,y = (105*j+34*t+120*k)%1100-40,95+25*math.cos(j*7+t*.7)+8*j
        u = 6*math.sin(j+t*3)
        d.line([(x-9,y-u),(x,y+2),(x+9,y-u)],fill=ink,width=2)
    if k==0:
        # Electric railway over the water.
        for x in range(15,W,138):
            d.polygon([(x,382),(x+45,382),(x+33,H),(x+6,H)],fill=ink)
        d.rectangle((0,376,W,396),fill=ink)
        for x in range(50,W,280):
            d.rectangle((x,274,x+4,377),fill=ink)
        d.line((0,288,W,288),fill=ink,width=2)
        for j in range(4):
            x=round(235*t-112-235*j)
            d.rounded_rectangle((x,310,x+231,372),radius=10,fill=ink)
            d.rectangle((x,354,x+229,357),fill="#e56a54")
            for i in range(8):
                px=x+10+i*27
                d.rectangle((px,322,px+18,344),fill=gold if (j+i)%3 else "#8e6262")
            d.rectangle((x+60,371,x+198,376),fill=ink)
    if k==1:
        for x,y,s in [(720-32*t,430,1.1),(372-10*t,362,.43)]:
            y += 2*math.sin(t*2)
            d.polygon([(x-88*s,y),(x+78*s,y),(x+53*s,y+16*s),(x-62*s,y+16*s)],fill=ink)
            d.polygon([(x,y-164*s),(x-73*s,y-9*s),(x,y-9*s)],fill="#352845")
            d.polygon([(x+6*s,y-134*s),(x+63*s,y-20*s),(x+6*s,y-9*s)],fill="#ffce8d")
            d.line((x,y-176*s,x,y),fill=ink,width=2)
        for i in range(7):
            x=round((i*222-t*180)%1500)-200
            d.rectangle((x,472,x+16,H),fill=ink)
        d.rectangle((0,480,W,488),fill=ink)
    if k==2:
        # Inside a passing train, window reflections and power poles.
        x = round(1150-(t*456)%1500)
        d.rectangle((x,0,x+22,H),fill=ink)
        for x in (-560,275,1100):
            d.line((x,0,x-120,H),fill=(255,220,182,22),width=135)
        d.rectangle((0,0,W,65),fill=ink)
        d.rectangle((0,458,W,H),fill=ink)
        for x in (-12,761):
            d.rounded_rectangle((x,34,x+52,496),18,fill=ink)
        d.rectangle((0,465,W,470),fill="#5d4361")
        for x in range(50,W,220):
            d.line((x,0,x,105),fill=ink,width=8)
            d.ellipse((x-26,94,x+26,146),outline=ink,width=9)
        d.rectangle((0,0,W,12),fill=gold)
    if k==3:
        d.polygon([(425,H),(550,418),(690,350),(800,364),(960,290),(960,H)],fill=ink)
        d.polygon([(657,376),(675,158),(721,158),(746,376)],fill=ink)
        d.rectangle((667,128,729,164),fill=ink)
        d.rectangle((676,134,720,154),fill=light)
        d.polygon([(657,128),(698,94),(739,128)],fill=ink)
        for y in (213,283):
            d.rectangle((694,y,702,y+18),fill=gold)
        dx = 860*math.sin(1.7*t)
        d.polygon([(696,143),(696+dx,143-abs(dx)*.15),(696+dx,143+abs(dx)*.15)],fill=(255,244,168,72))
    return im


def main():
    BUILD.mkdir(exist_ok=True,parents=True)
    music = BUILD/"coast.wav"
    subprocess.run([sys.executable, str(ROOT/"demo/compose.py"),str(music)],check=True)
    paths = []
    for k,name in enumerate(["train","sails","window","beacon"]):
        path = BUILD/f"{name}.mp4"
        paths.append(str(path))
        bg = base(k)
        cmd = ["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s","960x540",
               "-r","24","-i","pipe:0","-an","-c:v","libx264","-crf","16","-pix_fmt","yuv420p",str(path)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as p:
            for frame in range(6*24):
                p.stdin.write(draw(k,bg,frame/24).tobytes())
            p.stdin.close()
            if p.wait():
                raise RuntimeError("fixture encode failed")
    edit = [sys.executable,str(ROOT/"skills/music-storyboard/scripts/montage.py"),
            str(music),*paths,"--size","960x540","--fps","24"]
    subprocess.run([*edit,"--mode","drums","--every","2","--out",str(BUILD/"edit")],check=True)
    subprocess.run([*edit,"--mode","hybrid","--every","4","--guide",str(ROOT/"demo/coast-guide.json"),
                    "--out",str(BUILD/"story")],check=True)


if __name__=="__main__":
    main()
