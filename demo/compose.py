"""Original 15 s instrumental sketch. No samples or external libraries."""
import array
import math
import random
import sys
import wave
from pathlib import Path

rng = random.Random(814)
sr = 32000
mix = [0.]*(sr*15)
tau = math.tau

def add(at, duration, fn):
    start = round(sr*at)
    for j in range(min(round(duration*sr), len(mix)-start)):
        t = j/sr
        mix[start+j] += fn(t) * min(1, (duration-t)*18, t*900)

def note(t, n, amp, decay):
    f = 440 * 2**((n-69)/12)
    return amp*math.exp(-decay*t)*(math.sin(tau*f*t)+.32*math.sin(tau*f*2.003*t)+.13*math.sin(tau*f*3*t))

for bar, chord in enumerate([(50,57,60,65),(46,53,57,62),(41,48,53,60),(48,55,58,64),
                              (45,52,57,61),(38,45,53,60),(46,53,57,62),(41,48,55,60)]):
    s = bar*2
    for n in chord:
        add(s, 1 if bar==4 else 2.35, lambda t:.078*min(1,t*5)*note(t,n,1,.52))
    add(s, 1 if bar==4 else 1.8, lambda t:note(t,chord[0]-12,.15,1.4))
    for k in range(4 if bar!=4 else 2):
        beat=s+.5*k
        n=chord[[1,3,2,1][k]]+12
        add(beat, .48 if bar==4 else 1.25, lambda t:note(t,n,.106,4.7))
        if k==0 or bar>=2 and k%2==0 or bar>=5:
            add(beat,.42,lambda t:(.58 if bar>=5 else .34)*math.exp(-11*t)*math.sin(tau*(53*t+2*(1-math.exp(-45*t)))))
        if bar>=2 and k%2:
            add(beat,.16,lambda t:rng.uniform(-.14,.14)*math.exp(-24*t))
        if 2<=bar<=3 or bar>=5:
            add(beat+.25,.065,lambda t:rng.uniform(-.05,.05)*math.exp(-58*t))
add(7,2,lambda t:.055*(t/2)**3*rng.uniform(-1,1))
add(10,.68,lambda t:.23*math.exp(-6*t)*rng.uniform(-1,1))
for i,n in enumerate([81,79,77,76,74]):
    add(10+i*.75,1.8,lambda t:note(t,n,.102,2))
pcm=array.array("h",[round(28600*x/max_peak*min(1,(len(mix)-i)/13000))
                     for max_peak in [max(map(abs,mix))] for i,x in enumerate(mix)])
if sys.byteorder!="little":
    pcm.byteswap()
output = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("platform.wav")
with wave.open(str(output), "wb") as out:
    out.setparams((1,2,sr,0,"NONE",""))
    out.writeframes(pcm.tobytes())
