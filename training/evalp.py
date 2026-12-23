"""Closed-loop test: the policy plays alone, no rewinding. evaluate(tasks, weights or None for the macros)"""
from common import *
from demos import mutate
from multiprocessing import Pool
_w=None
def one(a):
    global _w
    t,wf,temp,seeds,mseed=a; g=start(t)
    if mseed: mutate(mseed)(g)
    s0=g.save()
    if wf and _w!=wf: g.set_net(np.load(wf)); _w=wf
    lim=int(min(900,3*t['len']+60)); res=[]
    for s in seeds:
        g.load(s0); g.step(0,1+s%9); g.aim('door',t['door'],t['targets'])
        r=g.perform('net' if wf else 'macros',lim,temp=temp,seed=s*7919+t['id'],full=False)
        res.append((r['won'],r['n'],1-float(r['here'].min())/max(1,float(r['here'][0])) if r['won']!=1 else 1.0))
    return t['id'],mseed,res
def evaluate(T,wf,temp=1.0,n=20,mut=None,procs=NP):
    J=[(t,wf,temp,list(range(k,min(n,k+10))),0 if mut is None else mut[t['id']]) for t in T for k in range(0,n,10)]
    J.sort(key=lambda j:-j[0]['len'])
    with Pool(procs,initializer=fresh) as p: R=p.map(one,J,chunksize=1)
    per={}
    for i,m,r in R: per.setdefault(i,[]).extend(r)
    return per
def summary(T,per):
    room={}
    for t in T:
        r=per[t['id']]; room.setdefault(t['room'],[]).append((np.mean([x[0]==1 for x in r]),np.mean([max(0,x[2]) for x in r]),np.mean([x[0]==-1 for x in r])))
    a=np.array([np.mean(v,0) for v in room.values()])
    return dict(success=round(a[:,0].mean()*100,1),progress=round(a[:,1].mean()*100,1),lost=round(a[:,2].mean()*100,1),rooms=len(a),tasks=len(T),
        any_=round(100*np.mean([any(x[0]==1 for x in per[t['id']]) for t in T]),1))
