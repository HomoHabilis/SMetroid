"""Crossings of unseen rooms that the first screening did not solve in 8 s: fresh tries with and without the network."""
from guide import *
if __name__=='__main__':
    wf,reps,lim=sys.argv[1],int(sys.argv[2]),float(sys.argv[3]); shares=[float(x) for x in sys.argv[4].split(',')]
    T=pickle.load(open(D+'tasks.pkl','rb')); test={t['room'] for t in T if t['split']=='test'}; allr={t['room'] for t in T}
    F=[t for t in pickle.load(open(D+'tasks_raw.pkl','rb')) if not t['found'] and (t['room'] in test or t['room'] not in allr)]
    for i,t in enumerate(F): t['id']=1000+i
    print('failed before, never trained on:',len(F),'rooms',len({t['room'] for t in F}),flush=True)
    J=[(t,wf,s,k+1,lim) for k in range(reps) for t in F for s in shares]; t0=time.time()
    with Pool(NP,initializer=fresh) as p: R=p.map(one,J,chunksize=1)
    pickle.dump(R,open(D+'guide2.pkl','wb'))
    for s in shares:
        q=[r for r in R if r[1]==s]; w={}
        for r in q: w.setdefault(r[0],[]).append(r[2])
        print('share',s,'solved runs',round(100*np.mean([r[2] for r in q]),1),'% crossings solved at least once',sum(any(v) for v in w.values()),'time when solved',round(float(np.median([r[4] for r in q if r[2]] or [0])),1),flush=True)
    print(round(time.time()-t0),'s')
