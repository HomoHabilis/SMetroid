"""Stage 2 examples: the aimed search, optionally with the network choosing part of its moves, on rooms where the network fails more often.
together.py OUT SECONDS SEED SHARE WEIGHTS"""
from common import *
from demos import HEAVY,TOOLS,armed,mutate,begin,rand_buttons,alive
from simplify import Checker,runs
from multiprocessing import Pool
import random
A=dict(AIMED); _w=None
TOOL_SHARE=float(os.environ.get('SM_TOOLS') or 0)  # share of jobs in rooms with walls and gaps that want a weapon
COURSES=float(os.environ.get('SM_COURSES') or .5)  # of those: practice gaps for the grapple beam
HEAVY_SHARE=float(os.environ.get('SM_HEAVY') or 0)  # share of jobs in heavily altered rooms: fewer disturbances each, so more layouts
def needed_shots(g,t,b,budget=7,k=None):
    """Takes out the shots that are not needed. Starts from the emulator's present state and returns to it."""
    c=Checker(g,None,k or goal(t)); b=np.array(b,np.uint16); n=c.ok(b,len(b))
    if not n: g.load(c.st); return None
    b=b[:n]
    if (b&0x2000).any():  # weapons looked at but not used
        nb=b&~np.uint16(0x2000); m=c.ok(nb,len(b)+4)
        if m: b=nb[:m]
        else:
            for p,q,_ in runs(b,0x2000)[::-1][:4]:
                nb=b.copy(); nb[p:q]=0; m=c.ok(nb,len(b)+4)
                if m: b=nb[:m]
        c.tests=1
    def drop(rs):
        nonlocal b
        if not rs or c.tests>=budget: return
        nb=b.copy()
        for p,q,_ in rs: nb[p:q]&=~np.uint16(0x40)
        m=c.ok(nb,len(b)+4)
        if m: b=nb[:m]; return
        if len(rs)>1: h=len(rs)//2; drop(rs[:h]); drop(rs[h:])
    drop([r for r in runs(b,0x40) if r[2]]); g.load(c.st); return b
def far_side(g):
    x,y=g.course[0]>>4,g.course[1]>>4; return dict(goal='region',targets=[y*g.u16(0x7a5)+x],rect=(16*x-16,16*y-16,16*x+32,16*y+32),weapons=31)
def course_job(a):
    """Crosses practice gaps, mostly with the grapple beam; also from disturbed positions on the way."""
    global _w
    T,seed,share,wf=a; r=random.Random(seed); out=[]; t=None; m=0
    try:
        if share and _w!=wf: G().set_net(np.load(wf)); _w=wf
        for _ in range(40):
            t=r.choice(T); m=TOOLS+2*r.randint(1,10**6); g=begin(t,m)
            if g.course: break
        else: return dict(task=0,m=m,failed=1,demos=[])
        g.seed=seed%100000*1000; k=far_side(g); end=g.course; base=dict(id=t['id'],visit=t['visit'],room=t['room'],door=t['door'],m=m); s0=g.save()
        def go(pre,secs,n):
            st=g.save(); g.inputs=[]; q=g.run_search('region',0,**{x:y for x,y in k.items() if x!='goal'},seconds=secs,workers=1,quant=4,solutions=3,extra=.5,acts=dict(A,weapon=1,walljump=0),policy=share)
            b=np.array(g.inputs,np.uint16)[::4]
            if not q.found: return None
            g.load(st); g.aim(**k); rope=bool(g.perform('given',given=b)['vec'][:,105].any()); more=g.branches(n,10,120,seed+len(out)); g.load(st); c=needed_shots(g,t,b,k=k)
            if c is not None and (rope or r.random()<.25):
                out.append(dict(base,pre=pre,sol=c,kind='branch',end=end,rope=rope))
                if rope: out.extend(dict(base,pre=pre,sol=x,kind='branch',end=e) for x,e in more)
            return b if rope else None
        raw=go([],7,3)
        for _ in range(4 if raw is not None else 0):
            g.load(s0); g.inputs=[]
            for b in raw[:r.randint(0,max(0,len(raw)-6))]: g.play(int(b),4)
            for b in rand_buttons(r,4*r.randint(1,8)) if r.random()<.7 else []:
                if alive(g,t): g.play(b,1)
            if alive(g,t): go(np.array(g.inputs,np.uint16),4,1)
        return dict(task=t['id'],m=m,demos=out)
    except Exception as e: return dict(task=t['id'],m=m,demos=out,err=repr(e))
def job(a):
    global _w
    t,m,seed,share,wf=a; t=armed(t,m); r=random.Random(seed); out=[]; hard='hard' in t
    try:
        if share and _w!=wf: G().set_net(np.load(wf)); _w=wf
        g=begin(t,m); s0=g.save(); g.seed=seed%100000*1000; kw=dict(acts=dict(A,**((t.get('kw') or {}).get('acts') or {})),policy=share)
        base=dict(id=t['id'],visit=t['visit'],room=t['room'],door=t['door'],m=m)
        res,sol=solve(g,t,12 if hard else 5,walls=True,**kw)
        if not res.found: return dict(task=t['id'],m=m,failed=1,demos=[])
        def add(st,pre,s,kind,br):
            for b,e in g.branches(br,10,120,seed+len(out)): out.append(dict(base,pre=pre,sol=b,kind='branch',end=e))
            g.load(st); s=needed_shots(g,t,s)
            if s is not None: out.append(dict(base,pre=pre,sol=s,kind=kind))
        if m>=TOOLS and r.random()<.8:  # mostly keep the rooms that did need a weapon
            g.load(s0); g.aim(**goal(t)); b=needed_shots(g,t,sol)
            if b is None or not (b&0x2000).any(): return dict(task=t['id'],m=m,demos=[])
        raw=sol; add(s0,[],sol,'clean',4)
        for k in range(2 if m>=HEAVY else 6):
            g.load(s0); g.inputs=[]; cut=r.randint(0,max(0,len(raw)-6))
            for b in raw[:cut]: g.play(int(b),4)
            if not alive(g,t): continue
            for b in rand_buttons(r,4*r.randint(1,12)):
                if not alive(g,t): break
                g.play(b,1)
            if not alive(g,t): continue
            st=g.save(); pre=np.array(g.inputs,np.uint16); res,s2=solve(g,t,3,walls=False,**kw)
            if res.found: add(st,pre,s2,'recover',2)
        return dict(task=t['id'],m=m,demos=out)
    except Exception as e: return dict(task=t['id'],m=m,demos=out,err=repr(e))
if __name__=='__main__':
    out,secs,sd,share,wf=sys.argv[1],float(sys.argv[2]),int(sys.argv[3]),float(sys.argv[4]),sys.argv[5]
    T=[t for t in pickle.load(open(D+TASKS,'rb')) if t['split']=='train']; r=random.Random(sd); t0=time.time(); res=[]; pend=[]
    if os.environ.get('SM_EFFORT'): W=[1.0 if 'hard' in t else (t['fr']/20000)**.5 for t in T]  # stage 3: by what the crossing costs the search
    else:
        fail=pickle.load(open(wf+'.train1.0.ev','rb')); W=[1.0 if 'hard' in t else .25+np.mean([x[0]!=1 for x in fail[t['id']]]) if t['id'] in fail else .6 for t in T]
    X=[t for t in T if 'tool' in t]; E=[t for t in T if 'hard' not in t and 'tool' not in t]
    with Pool(NP,initializer=fresh) as p:
        while True:
            while len(pend)<2*NP and time.time()-t0<secs:
                if r.random()<TOOL_SHARE:
                    if r.random()<COURSES: pend.append(p.apply_async(course_job,((r.sample(E,40),r.randint(1,10**6),share,wf),))); continue
                    t=r.choice(X) if X and r.random()<.5 else r.choice(E); m=0 if 'tool' in t and r.random()<.5 else TOOLS+1+2*r.randint(1,10**6)
                elif r.random()<HEAVY_SHARE: t=r.choice(E); m=HEAVY+r.randint(1,10**6)
                else: t=r.choices(T,W)[0]; m=0 if r.random()<(.8 if 'hard' in t else .5) else r.randint(1,10**6)
                pend.append(p.apply_async(job,((t,m,r.randint(1,10**6),share,wf),)))
            if not pend: break
            dn=[q for q in pend if q.ready()]
            for q in dn: pend.remove(q); res.append(q.get())
            if not dn: time.sleep(.05)
            elif len(res)%50==0: pickle.dump(res,open(out,'wb'))
    pickle.dump(res,open(out,'wb')); H={t['id'] for t in T if 'hard' in t}
    from collections import Counter
    print('together',round(time.time()-t0),'s jobs',len(res),'unsolved',sum('failed' in x for x in res),'err',sum('err' in x for x in res),[x['err'] for x in res if 'err' in x][:2],Counter(d['kind'] for x in res for d in x['demos']),
      'decisions',sum(len(d['sol']) for x in res for d in x['demos']),'with the rope',sum(bool(d.get('rope')) for x in res for d in x['demos']),'with a weapon chosen',sum((np.array(d['sol'])&0x2000).any() for x in res for d in x['demos']),'hard crossings solved',len({x['task'] for x in res if x['task'] in H and x['demos']}),'of',len(H),flush=True)
