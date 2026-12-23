"""Demonstrations as recipes: (visit, geometry change, buttons before, buttons to learn, goal). Usage: demos.py OUT SECONDS [rooms split]"""
from common import *
from multiprocessing import Pool
import random
HEAVY=10**7
def mutate(seed):
    """Moves blocks around: small platforms added, small holes made, away from doors and room edges.
    Seeds from HEAVY upwards change far more: about four times as many pieces, larger ones, and closer to doors and to Samus."""
    def f(g):
        heavy=seed>=HEAVY; near=2 if heavy else 4
        r=np.random.RandomState(seed); w,h=g.u16(0x7a5),g.u16(0x7a7); n=w*h
        lv=g.ram[0x10002:0x10002+2*n].view(np.uint16).reshape(h,w); bt=g.ram[0x16402:0x16402+n].reshape(h,w)
        ty=lv>>12; safe=np.ones((h,w),bool); safe[:3]=safe[-3:]=False; safe[:,:3]=safe[:,-3:]=False
        ys,xs=np.nonzero(ty==9)
        for y,x in zip(ys,xs): safe[max(0,y-near):y+near+1,max(0,x-near-1):x+near+2]=False
        sx,sy=g.x>>4,g.y>>4; safe[max(0,sy-near):sy+near+1,max(0,sx-near-1):sx+near+2]=False
        for _ in range(max(12,n//60) if heavy else max(3,n//250)):
            L=r.randint(1,10 if heavy else 6);H=r.randint(1,5 if heavy else 3)
            if r.rand()<.25: L,H=H,L
            x,y=r.randint(0,w-L),r.randint(0,h-H); box=(slice(y,y+H),slice(x,x+L))
            if not safe[box].all(): continue
            t=ty[box]; add=r.rand()<.6
            if add and (t==0).all(): lv[box]=lv[box]&0xfff|0x8000; bt[box]=0
            elif not add and (t==8).all(): lv[box]=lv[box]&0xfff; bt[box]=0
    return f
def begin(t,mseed):
    g=start(t)
    if mseed: mutate(mseed)(g)
    return g
def rand_buttons(r,frames):
    out=[]
    while len(out)<frames: out+= [act_word(r)]*r.randint(2,20)
    return out[:frames]
def act_word(r):
    b=r.choice([0,0x100,0x200,0x100,0x200])
    if r.random()<.5: b|=0x80
    if r.random()<.4: b|=0x8000
    if r.random()<.15: b|=0x40
    if r.random()<.15: b|=r.choice([0x800,0x400])
    if r.random()<.1: b|=r.choice([0x20,0x10])
    return b
def alive(g,t): return g.gs==8 and g.room==t['room'] and 0<g.hp<5000 and not g.u16(0x797)
def job(a):
    """One task: solve it, then disturb the solution at points along it and solve again from there."""
    t,mseed,seed,nper,sec=a; r=random.Random(seed); out=[]
    try:
        g=begin(t,mseed); s0=g.save(); g.seed=seed%100000*1000
        res,sol=solve(g,t,sec*2)
        if not res.found: return dict(task=t['id'],m=mseed,failed=1,demos=[])
        base=dict(id=t['id'],visit=t['visit'],room=t['room'],door=t['door'],m=mseed)
        out.append(dict(base,pre=[],sol=sol,kind='clean',fr=res.frames_run))
        for b,e in g.branches(8,10,120,seed): out.append(dict(base,pre=[],sol=b,kind='branch',end=e))
        for k in range(nper):
            g.load(s0); g.inputs=[]
            cut=r.randint(0,max(0,len(sol)-6)); pre=[]
            for b in sol[:cut]: g.play(int(b),4)
            if not alive(g,t): continue
            if r.random()<.3: # late or early by a few frames
                g.play(r.choice([0,int(sol[cut])]),r.choice([4,8,12]))
            else:
                for b in rand_buttons(r,4*r.randint(2,15)):
                    if not alive(g,t): break
                    g.play(b,1)
            if not alive(g,t): continue
            pre=np.array(g.inputs,np.uint16); 
            res,s2=solve(g,t,sec)
            if res.found: out.append(dict(base,pre=pre,sol=s2,kind='recover',fr=res.frames_run))
            if True:
                g2=[dict(base,pre=pre,sol=b,kind='branch',end=e) for b,e in g.branches(4,10,120,seed+k)]; out+=g2
        return dict(task=t['id'],m=mseed,demos=out)
    except Exception as e: return dict(task=t['id'],m=mseed,demos=out,err=repr(e))
def tasks():
    T=[t for t in pickle.load(open(D+'tasks_raw.pkl','rb')) if t['found']]
    T.sort(key=lambda t:(t['visit'],t['door']))
    for i,t in enumerate(T): t['id']=i
    return T
if __name__=='__main__':
    out,secs=sys.argv[1],float(sys.argv[2]); T=pickle.load(open(D+'tasks.pkl','rb')); tr=[t for t in T if t['split']=='train']
    r=random.Random(int(sys.argv[3]) if len(sys.argv)>3 else 1); t0=time.time(); res=[]
    def jobs():
        k=0
        while time.time()-t0<secs:
            order=tr[:]; r.shuffle(order)
            for t in order:
                if time.time()-t0>=secs: return
                k+=1; yield (t,0 if r.random()<.4 else r.randint(1,10**6),r.randint(1,10**6),6,2.5)
    with Pool(NP,initializer=fresh) as p:
        # feed lazily so the time limit holds
        import itertools; it=jobs(); pend=[]
        while True:
            while len(pend)<2*NP:
                j=next(it,None)
                if j is None: break
                pend.append(p.apply_async(job,(j,)))
            if not pend: break
            done=[q for q in pend if q.ready()]
            for q in done: pend.remove(q); res.append(q.get())
            if not done: time.sleep(.05)
            if done and len(res)%50==0: pickle.dump(res,open(out,'wb'))
    pickle.dump(res,open(out,'wb'))
    from collections import Counter
    print(round(time.time()-t0),'jobs',len(res),'unsolved',sum('failed' in x for x in res),'err',sum('err' in x for x in res),Counter(d['kind'] for x in res for d in x['demos']),
      'decisions',sum(len(d['sol']) for x in res for d in x['demos']))
