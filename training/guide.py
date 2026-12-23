"""Does the network make the search faster? Unseen rooms, one core per search, stop at the first solution.
guide.py WEIGHTS SHARE REPEATS LIMIT"""
from common import *
from demos import mutate
from multiprocessing import Pool
_w=None
def one(a):
    global _w
    t,wf,share,seed,lim=a; g=start(t)
    if _w!=wf: g.set_net(np.load(wf)); _w=wf
    g.step(0,1+seed%9); g.seed=seed*1000+t['id']
    n=len(g.inputs)
    r=g.run_search('door',t['door'],targets=t['targets'],seconds=lim,solutions=1,extra=0.0,hurt_seconds=0.0,workers=1,weapons=1,quant=4,policy=share); b=g.inputs[n::4]
    return t['id'],share,bool(r.found),r.frames_run if r.found else None,r.seconds,len(b) if r.found else None
if __name__=='__main__':
    wf,reps,lim=sys.argv[1],int(sys.argv[2]),float(sys.argv[3]); shares=[float(x) for x in sys.argv[4].split(',')]
    T=pickle.load(open(D+'tasks.pkl','rb')); te=[t for t in T if t['split']=='test']
    J=[(t,wf,s,k+1,lim) for k in range(reps) for t in te for s in shares]
    t0=time.time()
    with Pool(NP,initializer=fresh) as p: R=p.map(one,J,chunksize=1)
    pickle.dump(R,open(D+'guide.pkl','wb'))
    for s in shares:
        q=[r for r in R if r[1]==s]; sec=np.array([r[4] if r[2] else lim for r in q])
        by={}
        for r in q: by.setdefault(r[0],[]).append(r[4] if r[2] else lim)
        hard=[i for i in by if np.mean([ (r[4] if r[2] else lim) for r in R if r[0]==i and r[1]==shares[0]])>2]
        print('net share',s,'solved',round(100*np.mean([r[2] for r in q]),1),'mean s',round(sec.mean(),2),'median',round(float(np.median(sec)),2),'p90',round(float(np.quantile(sec,.9)),2),
          'hard crossings',len(hard),'mean s',round(float(np.mean([np.mean(by[i]) for i in hard])),2),'solution length',np.median([r[5] for r in q if r[2]]))
    print(round(time.time()-t0),'s')
