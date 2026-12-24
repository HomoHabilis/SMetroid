"""feats.py IN.pkl OUT.npz : replay demonstration recipes and record what the network would have seen."""
from common import *
from demos import mutate,armed
from multiprocessing import Pool
def goal_of(g,d,T):
    if d['kind']=='branch':
        w,h=g.u16(0x7a5),g.u16(0x7a7); x,y=d['end'][0]>>4,d['end'][1]>>4
        if not(0<=x<w and 0<=y<h): return None
        return dict(goal='region',targets=[y*w+x],rect=(16*x-16,16*y-16,16*x+32,16*y+32),weapons=goal(armed(T[(d['visit'],d['door'])],d['m'])).get('weapons',1))
    return goal(armed(T[(d['visit'],d['door'])],d['m']))
def one(ds):
    T=TT(); out=[]; key=None
    for d in ds:
        g=G(); k2=(d['visit'],d['m'],bytes(np.array(d['pre'],np.uint16)))
        if k2==key: g.load(st)
        else:
            g.unfreeze(V()[d['visit']]['state']); g.ram[0x9d2]=0
            if d['m']: mutate(d['m'])(g)
            for b in d['pre']: g.step(int(b),1)
            key,st=k2,g.save()
        k=goal_of(g,d,T)
        if k is None: continue
        g.aim(**k); r=g.perform('given',given=d['sol']); n=r['n']
        if n<3: continue
        if d['kind']=='branch':
            if r['won']!=1 or r['here'][0]<4 or n>5*r['here'][0]+8: continue
        elif r['won']!=1: out.append('bad'); continue
        out.append(dict(bits=r['bits'],dist=r['dist'],vec=r['vec'].astype(np.float16),act=r['act'],here=r['here'],
            togo=np.arange(n,0,-1,dtype=np.float32),room=np.full(n,d['room'],np.int32),kind=np.full(n,dict(clean=0,recover=1,branch=2,dagger=3)[d['kind']],np.int8)))
    return out
_T=None
def TT():
    global _T
    if _T is None: _T={(t['visit'],t['door']):t for t in pickle.load(open(D+TASKS,'rb'))}
    return _T
def run(inp,outp):
    t0=time.time(); ds=[d for x in pickle.load(open(inp,'rb')) for d in x['demos']]
    ds.sort(key=lambda d:(d['visit'],d['m'],bytes(np.array(d['pre'],np.uint16))))
    with Pool(NP,initializer=fresh) as p: rs=sum(p.imap_unordered(one,[ds[i:i+20] for i in range(0,len(ds),20)]),[])
    bad=sum(isinstance(r,str) for r in rs); rs=[r for r in rs if not isinstance(r,str)]
    np.savez(outp,**{k:np.concatenate([r[k] for r in rs]) for k in rs[0]})
    print('feats',outp,'demos',len(rs),'of',len(ds),'not reproduced',bad,'samples',sum(len(r['act']) for r in rs),round(time.time()-t0),'s',flush=True)
if __name__=='__main__': run(sys.argv[1],sys.argv[2])
