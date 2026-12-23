"""film.py WEIGHTS OUT.mp4 [CROSSINGS]: the network crossing rooms it never trained on, one try after another until each works."""
from common import *
import ctypes as C
import subprocess, random
wf,out,k=sys.argv[1],sys.argv[2],int(sys.argv[3]) if len(sys.argv)>3 else 6
T=[t for t in pickle.load(open(D+'tasks.pkl','rb')) if t['split']=='test' and 60<=t['len']<=260]; random.Random(4).shuffle(T)
seen=set(); g=G(); g.set_net(np.load(wf)); ff=None; done=0
for t in T:
    if done>=k: break
    if t['room'] in seen: continue
    seen.add(t['room'])
    for s in range(6):
        start(t); s0=g.save(); g.aim('door',t['door'],t['targets']); q=g.perform('net',400,seed=s+1,full=False)
        if q['won']==1: break
    else: print(f"room {t['room']:04X}: not crossed in 6 tries"); continue
    print(f"room {t['room']:04X}: crossed in {q['n']*4/50:.1f} s of game time, try {s+1}")
    g.load(s0); g.lib.sm_refresh_video(); first=True
    for b in list(q['buttons'])+[0]*6:
        for _ in range(4):
            g.step(int(b),1,True); w,h=C.c_uint(),C.c_uint(); p=g.lib.sm_frame(C.byref(w),C.byref(h))
            if not w.value: continue
            im=np.ctypeslib.as_array((C.c_uint8*(w.value*h.value*4)).from_address(p)).reshape(h.value,w.value,4)[:224,:256]
            if ff is None:
                size=f'{im.shape[1]}x{im.shape[0]}'
                ff=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgba','-s',size,'-r','50','-i','-','-vf','scale=iw*2:ih*2:flags=neighbor','-c:v','libx264','-pix_fmt','yuv420p','-crf','27','-preset','slow','-movflags','+faststart',out],stdin=subprocess.PIPE)
            ff.stdin.write(im.tobytes())
    done+=1
if ff: ff.stdin.close(); ff.wait()
