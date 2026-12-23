"""How much play is needed to pass a crossing: the search with rewinds against the network and the hand-written moves starting over.
effort.py WEIGHTS"""
from evalp import *
def srch(a):
    t,m,share,wf,k=a; g=start(t)
    if m: mutate(m)(g)
    if share: g.set_net(np.load(wf))
    g.seed=1000*k+7
    r=g.run_search('door',t['door'],targets=t['targets'],seconds=20,workers=1,weapons=1,quant=4,solutions=1,extra=0,acts=dict(AIMED,walljump=0.0),policy=share,commit=False)
    return t['id'],bool(r.found),r.frames_run,r.nodes,r.frames_out,r.seconds
def needed(per,T):
    """Tries until the first success, averaged over random orders of the tries made; frames counted as played."""
    r=np.random.default_rng(0); tr=[];fr=[];ps=0
    for t in T:
        x=per[t['id']]
        if not any(y[0]==1 for y in x): continue
        ps+=1; a=[];b=[]
        for _ in range(200):
            o=r.permutation(len(x)); k=next(i for i,j in enumerate(o) if x[j][0]==1); a.append(k+1); b.append(sum(4*x[j][1] for j in o[:k+1]))
        tr.append(np.mean(a)); fr.append(np.mean(b))
    return ps,len(T),'tries median %.1f mean %.1f; frames median %.0f mean %.0f'%(np.median(tr),np.mean(tr),np.median(fr),np.mean(fr))
if __name__=='__main__':
    wf=sys.argv[1]; V0=[t for t in pickle.load(open(D+'tasks2.pkl','rb')) if t['split']=='valid' and 'hard' not in t]; A=pickle.load(open(D+'altval.pkl','rb'))
    for name,T in (('check rooms',V0),('altered copies',A)):
        for lab,sh in (('search',0),('search+network',.7)):
            with Pool(NP,initializer=fresh) as p: R=p.map(srch,[(t,t.get('m',0) if T is A else 0,sh,wf,k) for t in T for k in range(3 if T is V0 else 1)],chunksize=1)
            ok=[r for r in R if r[1]]; L={t['id']:4*t['len'] for t in T}
            print(name,lab,'passed',len(ok),'of',len(R),'frames median',np.median([r[2] for r in ok]),'mean',round(np.mean([r[2] for r in ok])),'nodes median',np.median([r[3] for r in ok]),'mean',round(np.mean([r[3] for r in ok])),'play/crossing length median',round(np.median([r[2]/L[r[0]] for r in ok]),1),'solution frames median',np.median([r[4] for r in ok]),flush=True)
        mut={t['id']:t['m'] for t in T} if T is A else None
        for lab,w in (('network',wf),('hand-written',None)):
            print(name,lab,'passed %d of %d, %s'%needed(evaluate(T,w,n=20,mut=mut),T),flush=True)
