"""Rooms that are both unseen and altered (blocks added and removed at random): solvable ones only, network against macros."""
from evalp import *
def solvable(a):
    t,m=a; g=start(t); mutate(m)(g)
    r=g.run_search('door',t['door'],targets=t['targets'],seconds=6,workers=1,weapons=1,quant=4,solutions=2,extra=.3,commit=False)
    return t['id'],m,bool(r.found),r.frames_out//4
if __name__=='__main__':
    T=[t for t in pickle.load(open(D+'tasks.pkl','rb')) if t['split']=='test']
    with Pool(NP,initializer=fresh) as p: S=p.map(solvable,[(t,900000+t['id']) for t in T],chunksize=1)
    ok={i:(m,n) for i,m,f,n in S if f}; A=[dict(t,len=ok[t['id']][1]) for t in T if t['id'] in ok]; mut={i:m for i,(m,n) in ok.items()}
    print('altered crossings the search can still solve',len(A),'of',len(T),flush=True)
    for name,w in (('macros',None),('network',D+'w_hist.npy')):
        s=summary(A,evaluate(A,w,n=10,mut=mut)); print(name,{k:float(v) for k,v in s.items()},flush=True)
    a,b=[pickle.load(open(D+f,'rb')) for f in ('base_macros.pkl','w_hist.npy.test1.0.ev')]; rooms={}
    for t in T: rooms.setdefault(t['room'],[]).append([np.mean([x[0]==1 for x in p[t['id']]]) for p in (a,b)])
    M=np.array([np.mean(v,0) for v in rooms.values()]); r=np.random.default_rng(0); q=[np.diff(M[r.integers(0,len(M),len(M))].mean(0))[0] for _ in range(5000)]
    print('unaltered: gain in points',round(100*float(np.diff(M.mean(0))[0]),1),'95% range',np.round(100*np.quantile(q,[.025,.975]),1),'rooms better',int((M[:,1]>M[:,0]).sum()),'worse',int((M[:,1]<M[:,0]).sum()))
