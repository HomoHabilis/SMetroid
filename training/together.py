"""Stage 2 examples: the aimed search, optionally with the network choosing part of its moves, on rooms where the network fails more often.
together.py OUT SECONDS SEED SHARE WEIGHTS"""
from common import *
from demos import HEAVY,mutate,begin,rand_buttons,alive
from simplify import Checker,runs
from multiprocessing import Pool
import random
A=dict(AIMED); _w=None
HEAVY_SHARE=float(os.environ.get('SM_HEAVY') or 0)  # share of jobs in heavily altered rooms: fewer disturbances each, so more layouts
def goal(t): return dict(goal='door',arg=t['door'],targets=t['targets'])
def needed_shots(g,t,b,budget=7):
    """Takes out the shots that are not needed. Starts from the emulator's present state and returns to it."""
    c=Checker(g,None,goal(t)); b=np.array(b,np.uint16); n=c.ok(b,len(b))
    if not n: g.load(c.st); return None
    b=b[:n]
    def drop(rs):
        nonlocal b
        if not rs or c.tests>=budget: return
        nb=b.copy()
        for p,q,_ in rs: nb[p:q]&=~np.uint16(0x40)
        m=c.ok(nb,len(b)+4)
        if m: b=nb[:m]; return
        if len(rs)>1: h=len(rs)//2; drop(rs[:h]); drop(rs[h:])
    drop([r for r in runs(b,0x40) if r[2]]); g.load(c.st); return b
def job(a):
    global _w
    t,m,seed,share,wf=a; r=random.Random(seed); out=[]; hard='hard' in t
    try:
        if share and _w!=wf: G().set_net(np.load(wf)); _w=wf
        g=begin(t,m); s0=g.save(); g.seed=seed%100000*1000; kw=dict(acts=A,policy=share)
        base=dict(id=t['id'],visit=t['visit'],room=t['room'],door=t['door'],m=m)
        res,sol=solve(g,t,12 if hard else 5,walls=True,**kw)
        if not res.found: return dict(task=t['id'],m=m,failed=1,demos=[])
        def add(st,pre,s,kind,br):
            for b,e in g.branches(br,10,120,seed+len(out)): out.append(dict(base,pre=pre,sol=b,kind='branch',end=e))
            g.load(st); s=needed_shots(g,t,s)
            if s is not None: out.append(dict(base,pre=pre,sol=s,kind=kind))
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
    T=[t for t in pickle.load(open(D+'tasks2.pkl','rb')) if t['split']=='train']; r=random.Random(sd); t0=time.time(); res=[]; pend=[]
    fail=pickle.load(open(wf+'.train1.0.ev','rb')); W=[1.0 if 'hard' in t else .25+np.mean([x[0]!=1 for x in fail[t['id']]]) if t['id'] in fail else .6 for t in T]
    E=[t for t in T if 'hard' not in t]
    with Pool(NP,initializer=fresh) as p:
        while True:
            while len(pend)<2*NP and time.time()-t0<secs:
                if r.random()<HEAVY_SHARE: t=r.choice(E); m=HEAVY+r.randint(1,10**6)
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
      'decisions',sum(len(d['sol']) for x in res for d in x['demos']),'hard crossings solved',len({x['task'] for x in res if x['task'] in H and x['demos']}),'of',len(H),flush=True)
