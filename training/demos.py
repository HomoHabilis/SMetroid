"""Demonstrations as recipes: (visit, geometry change, buttons before, buttons to learn, goal). Usage: demos.py OUT SECONDS [rooms split]"""
from common import *
from multiprocessing import Pool
import random
HEAVY=10**7
TOOLS=2*10**7
ARMS=dict(weapons=31,w_ammo=6.0,acts=dict(weapon=1.5,shoot=1.5))
def armed(t,m):
    """The task as it stands in a room altered with seed m: practice rooms allow every weapon."""
    return dict(t,kw=ARMS) if m>=TOOLS else t
def course(seed):
    """A practice course for the grapple beam: a gap too wide to jump, too deep to climb out of, under grapple blocks, built somewhere
    in the room with Samus put at its near side. Leaves the far side in g.course as (x, y) in pixels, or None if there is no space."""
    def f(g):
        g.course=None; r=np.random.RandomState(seed); w,h=g.u16(0x7a5),g.u16(0x7a7); n=w*h
        L=r.randint(9,19); up=r.randint(7,12); deep=r.randint(6,10); far=r.randint(3,6); near=r.randint(3,8); level=r.randint(-2,3) if r.rand()<.4 else 0
        W_,H_=near+L+far+2,up+deep+2
        if w<W_+2 or h<H_+2 or g.u16(0x196e) in (2,4,6): return
        lv=g.ram[0x10002:0x10002+2*n].view(np.uint16).reshape(h,w); bt=g.ram[0x16402:0x16402+n].reshape(h,w); ty=lv>>12
        for _ in range(20):
            x0,y0=r.randint(1,w-W_),r.randint(1,h-H_)
            if not (ty[y0:y0+H_,x0:x0+W_]==9).any(): break
        else: return
        d=1 if r.rand()<.5 else -1; col=lambda q:x0+1+q if d>0 else x0+W_-2-q; fl=y0+1+up
        lv[y0:y0+H_,x0:x0+W_]=lv[y0:y0+H_,x0:x0+W_]&0xfff|0x8000; bt[y0:y0+H_,x0:x0+W_]=0
        def put(y,x,t): lv[y,x]=lv[y,x]&0xfff|t<<12
        for q in range(near+L+far):
            for y in range(y0+1,fl if q<near else fl+deep if q<near+L else fl+level): put(y,col(q),0)
        q=near+r.randint(0,5)
        while q<near+L: put(fl-r.randint(5,min(9,up+1)),col(q),0xe); q+=r.randint(3,8)
        x,y=16*col(r.randint(0,near-1))+8,16*fl-g.u16(0xb00)
        def word(a,v): g.ram[a]=v&255; g.ram[a+1]=v>>8
        for a,v in ((0xaf6,x),(0xafa,y),(0xb10,x),(0xb14,y),(0x911,min(max(0,x-128),16*w-256)),(0x915,min(max(0,y-112),16*h-256))): word(a,v)
        for a in (0x9a3,0x9a5): g.ram[a]=g.ram[a]&0xdc|0x40
        g.course=(16*col(near+L+1)+8,16*(fl+level)-16)
    return f
def barriers(seed):
    """Practice with weapons: Samus gets ammunition and the grapple beam; walls and floors that only a super missile, a power bomb
    or a beam opens close passages."""
    def f(g):
        r=np.random.RandomState(seed); w,h=g.u16(0x7a5),g.u16(0x7a7); n=w*h
        for now,most,k in ((0x9c6,0x9c8,10),(0x9ca,0x9cc,5),(0x9ce,0x9d0,5)):
            for a in (now,most):
                if g.u16(a)<k: g.ram[a]=k; g.ram[a+1]=0
        g.ram[0x9a3]|=0x40; g.ram[0x9a5]|=0x40; g.ram[0x9a2]|=4; g.ram[0x9a4]|=4
        lv=g.ram[0x10002:0x10002+2*n].view(np.uint16).reshape(h,w); bt=g.ram[0x16402:0x16402+n].reshape(h,w)
        ty=lv>>12; safe=np.ones((h,w),bool); safe[:2]=safe[-2:]=False; safe[:,:2]=safe[:,-2:]=False
        for y,x in zip(*np.nonzero(ty==9)): safe[max(0,y-4):y+5,max(0,x-4):x+5]=False
        sx,sy=g.x>>4,g.y>>4; safe[max(0,sy-3):sy+4,max(0,sx-4):sx+5]=False
        air=(ty==0)&safe; spots=np.argwhere(air)
        def put(y,x,t,b): lv[y,x]=lv[y,x]&0xfff|t<<12; bt[y,x]=b
        made=0
        for _ in range(60):
            if made>=max(2,n//500) or not len(spots): break
            y,x=spots[r.randint(len(spots))]; kind=r.rand()
            up=r.rand()<.7; a=b=y if up else x; line=ty[:,x] if up else ty[y]; ok=safe[:,x] if up else safe[y]
            while line[a-1]==0 and a>1: a-=1
            while line[b+1]==0 and b<len(line)-2: b+=1
            if b-a>8 or line[a-1]!=8 or line[b+1]!=8 or not ok[a:b+1].all(): continue
            code=0xa if kind<.5 else 8 if kind<.85 else 0
            for q in range(a,b+1): put(q if up else y,x if up else q,0xc,code)
            made+=1
    return f
def mutate(seed):
    """Moves blocks around: small platforms added, small holes made, away from doors and room edges.
    Seeds from HEAVY upwards change far more: about four times as many pieces, larger ones, and closer to doors and to Samus."""
    if seed>=TOOLS: return course(seed) if seed%2==0 else barriers(seed)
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
