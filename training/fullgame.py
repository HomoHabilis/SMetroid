"""Every room crossing of the winning run, done the way the full solver does it (weapons, locks, run-ups, ledges), with and
without the network's help. The same starts for both, side by side on the same machine.
fullgame.py WEIGHTS OUT SHARES SECONDS [test]      SHARES like 0,0.7;  test: only crossings of rooms the network never trained on"""
from common import *
from smsolver.campaign import Campaign
from multiprocessing import Pool
import random
class Counted(Counting):
    def run_search(self,*a,**kw):
        kw.setdefault('workers',1); r=super().run_search(*a,**kw); self.tally[0]+=r.frames_run; self.tally[1]+=r.seconds; self.tally[2]+=r.nodes; return r
_g=None
def game(wf):
    global _g
    if _g is None: _g=Counted(arena_mb=900,max_nodes=60000); wf and _g.set_net(np.load(wf))
    return _g
def job(a):
    i,share,seed,wf=a; v=V()[i]; g=game(wf); t=time.time()
    try:
        g.unfreeze(v['state']); g.inputs=[]; g.seed=seed; g.share=share; g.tally=[0,0.0,0]; log=[]
        c=Campaign(g,'/tmp',log=lambda *x,**k:log.append(' '.join(map(str,x)))); c.stocking=True; c.save=lambda tag:None  # no detours for ammunition, no checkpoints
        t=time.time(); hp=g.hp; ok=bool(c.step_door(('door',v['door']),('at',),10)); return dict(visit=i,share=share,seed=seed,ok=ok and g.hp>0,sec=time.time()-t,play=len(g.inputs),hurt=hp-g.hp,run=g.tally,log=log[-3:])
    except Exception as e: return dict(visit=i,share=share,seed=seed,ok=False,sec=time.time()-t,err=repr(e))
if __name__=='__main__':
    wf,out,shares,secs=sys.argv[1],sys.argv[2],[float(x) for x in sys.argv[3].split(',')],float(sys.argv[4]); test={t['room'] for t in pickle.load(open(D+TASKS,'rb')) if t['split'] in ('test','test2')}
    I=[i for i,v in enumerate(V()) if v.get('door') and (len(sys.argv)<6 or v['room'] in test)]; r=random.Random(5); r.shuffle(I); t0=time.time(); res=[]; pend=[]; J=[(i,s,1000*i+7,wf) for i in I for s in r.sample(shares,len(shares))]
    print('crossings',len(I),flush=True)
    with Pool(NP) as p:
        while True:
            while J and len(pend)<NP and (time.time()-t0<secs or len(J)%len(shares)): pend.append(p.apply_async(job,(J.pop(0),)))
            if not pend: break
            for q in [q for q in pend if q.ready()]: pend.remove(q); res.append(q.get()); pickle.dump(res,open(out,'wb')) if len(res)%20==0 else None
            time.sleep(.02)
    pickle.dump(res,open(out,'wb')); print('done',len(res),round(time.time()-t0))
