"""dagger.py WEIGHTS OUT SECONDS SEED: the network plays the training rooms; from where it gets stuck or dies, the search shows the way."""
from common import *
from demos import begin,alive
from multiprocessing import Pool
import random
_w=None
def job(a):
    global _w
    t,m,seed,wf,temp=a; r=random.Random(seed); out=[]; won=0; plays=0
    try:
        g=begin(t,m); s0=g.save(); g.seed=seed%100000*1000
        if _w!=wf: g.set_net(np.load(wf)); _w=wf
        lim=int(min(500,2*t['len']+40)); base=dict(id=t['id'],visit=t['visit'],room=t['room'],door=t['door'],m=m)
        for k in range(4):
            g.load(s0); g.inputs=[]; g.play(0,1+r.randint(0,8)); lead=g.save(); pre0=list(g.inputs)
            g.aim('door',t['door'],t['targets']); q=g.perform('net',lim,temp=temp,seed=r.randint(1,10**8),full=False); plays+=1
            if q['won']==1: won+=1; 
            n=q['n']
            if n<8: continue
            if q['won']==1: cuts=[r.randint(0,n-4)] if k==0 and n>1.7*t['len'] else []
            elif q['won']==-1: cuts=[max(0,n-r.randint(8,25)),max(0,n-r.randint(25,60))]
            else: cuts=[r.randint(n//3,n-1),r.randint(n//3,n-1),int(np.argmin(q['here']))]
            for c in cuts:
                g.load(lead); g.inputs=pre0[:]
                for b in q['buttons'][:c]: g.play(int(b),4)
                if not alive(g,t): continue
                pre=np.array(g.inputs,np.uint16); res,s2=solve(g,t,3)
                if res.found: out.append(dict(base,pre=pre,sol=s2,kind='dagger',fr=res.frames_run))
                g2=[dict(base,pre=pre,sol=b,kind='branch',end=e) for b,e in g.branches(1,10,100,seed+k)]; out+=g2
        return dict(task=t['id'],m=m,demos=out,won=won,plays=plays)
    except Exception as e: return dict(task=t['id'],m=m,demos=out,err=repr(e),won=won,plays=plays)
if __name__=='__main__':
    wf,out,secs,sd=sys.argv[1],sys.argv[2],float(sys.argv[3]),int(sys.argv[4])
    T=[t for t in pickle.load(open(D+'tasks.pkl','rb')) if t['split']=='train']; r=random.Random(sd); t0=time.time(); res=[]; pend=[]
    def jobs():
        while True:
            o=T[:]; r.shuffle(o)
            for t in o: yield (t,0 if r.random()<.5 else r.randint(1,10**6),r.randint(1,10**6),wf,1.0 if r.random()<.5 else .6)
    it=jobs()
    with Pool(NP,initializer=fresh) as p:
        while True:
            while len(pend)<2*NP and time.time()-t0<secs: pend.append(p.apply_async(job,(next(it),)))
            if not pend: break
            dn=[q for q in pend if q.ready()]
            for q in dn: pend.remove(q); res.append(q.get())
            if not dn: time.sleep(.05)
    pickle.dump(res,open(out,'wb'))
    print('dagger',round(time.time()-t0),'jobs',len(res),'err',sum('err' in x for x in res),'train win rate unaltered',round(sum(x['won'] for x in res if not x['m'])/max(1,sum(x['plays'] for x in res if not x['m'])),3),
      'altered',round(sum(x['won'] for x in res if x['m'])/max(1,sum(x['plays'] for x in res if x['m'])),3),'fixes',sum(d['kind']=='dagger' for x in res for d in x['demos']),'decisions',sum(len(d['sol']) for x in res for d in x['demos']),flush=True)
