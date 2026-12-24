"""How much searching the validation crossings take with different networks at 70% of the moves, against the search alone.
searchval.py SEEDS OUT WEIGHTS... ("none" for the search alone, w.npy@0.4 for another share)   same crossings and seeds for all; SM_SPLIT chooses another split"""
from evalp import *
def srch(a):
    t,wf,k,lim=a; g=start(t); wf0,_,sh=wf.partition('@'); share=0 if wf=='none' else float(sh or .7)
    if share: g.set_net(np.load(wf0))
    g.seed=1000*k+7
    r=g.run_search('door',t['door'],targets=t['targets'],seconds=lim,**dict(dict(workers=1,weapons=1,quant=4,solutions=1,extra=0,policy=share,commit=False),**{k:v for k,v in (t.get('kw') or {}).items() if k!='acts'}),acts=dict(AIMED,walljump=0.3,**((t.get('kw') or {}).get('acts') or {})))
    return t['id'],k,wf,bool(r.found),r.frames_run,r.nodes,r.frames_out
if __name__=='__main__':
    n,out,W=int(sys.argv[1]),sys.argv[2],sys.argv[3:]; sp=os.environ.get('SM_SPLIT') or 'valid'; T=[t for t in pickle.load(open(D+TASKS,'rb')) if t['split']==sp and 'hard' not in t]
    J=[(t,w,k,12) for t in T for k in range(n) for w in W]; t0=time.time()
    with Pool(NP,initializer=fresh) as p: R=p.map(srch,J,chunksize=1)
    pickle.dump(R,open(D+out,'wb')); P={(i,k,w):(ok,fr,nd,ln) for i,k,w,ok,fr,nd,ln in R}; room={t['id']:t['room'] for t in T}; rooms=sorted(set(room.values())); rng=np.random.default_rng(0)
    print(sp,'crossings',len(T),'rooms',len(rooms),'seeds',n,round(time.time()-t0),'s')
    for w in W:
        q=[(i,k) for i in room for k in range(n)]; f=np.array([P[i,k,w][1] for i,k in q],float); b=np.array([P[i,k,W[0]][1] for i,k in q],float); by=[[j for j,(i,k) in enumerate(q) if room[i]==r] for r in rooms]
        bs=[f[j].sum()/b[j].sum() for j in (np.concatenate([by[x] for x in rng.integers(0,len(rooms),len(rooms))]) for _ in range(2000))]
        print(os.path.basename(w),'passed',sum(P[i,k,w][0] for i,k in q),'of',len(q),'frames searched: total M',round(f.sum()/1e6,2),'median',np.median(f),'against',os.path.basename(W[0]),round(f.sum()/b.sum(),2),np.quantile(bs,[.025,.975]).round(2),'saved positions median',np.median([P[i,k,w][2] for i,k in q]),flush=True)
