from common import *
from multiprocessing import Pool
def one(t):
    try:
        g=start(t); s0=g.save()
        r,b=solve(g,t,8)
        return dict(t,found=r.found,sec=r.seconds,fr=r.frames_run,sol=b if r.found else None,len=len(b),hp1=g.hp)
    except Exception as e: return dict(t,found=0,err=repr(e))
if __name__=='__main__':
    g=G(); T=[];seen={}
    import random; random.seed(0)
    order=list(range(len(V())));random.shuffle(order)
    for i in order:
        v=V()[i]
        if v['room'] in (0xdf45,0xdf8d,0xdfd7,0xe021,0xe06b,0xe0b5): continue # Ceres: scripted
        g.unfreeze(v['state']); R=g.map.room(v['room'])
        if g.u16(0x7a5)*g.u16(0x7a7)==0: continue
        for idx,d in enumerate(R.doors):
            if not d.dest or d.elevator: continue
            key=(v['room'],v['entry'],d.ptr); items=v['items']
            if key in seen and (items in seen[key] or len(seen[key])>=2): continue
            tg=g.door_targets(idx)
            if not len(tg): continue
            g.aim('door',d.ptr,tg); q=g.perform('macros',1,full=False); h=float(q['here'][0]) if q['n'] else 0
            if not 12<=h<1500: continue
            seen.setdefault(key,set()).add(items)
            T.append(dict(visit=i,room=v['room'],entry=v['entry'],door=d.ptr,targets=tg,d0=h,items=items))
    print(len(T),'candidates',len({t['room'] for t in T}),'rooms',flush=True)
    del g
    t0=time.time()
    random.shuffle(T); per={};keep=[]
    for t in T:
        k=(t['room'],t['door'])
        if per.get(k,0)<2 and per.get(t['room'],0)<6: per[k]=per.get(k,0)+1; per[t['room']]=per.get(t['room'],0)+1; keep.append(t)
    T=keep; print('kept',len(T),flush=True); out=[]
    with Pool(NP,initializer=fresh) as p:
        for o in p.imap_unordered(one,T,chunksize=1):
            out.append(o)
            if len(out)%40==0: pickle.dump(out,open(D+'tasks_raw.pkl','wb')); print(len(out),sum(t['found'] for t in out),round(time.time()-t0),flush=True)
    pickle.dump(out,open(D+'tasks_raw.pkl','wb'))
    ok=[t for t in out if t['found']]
    print(time.time()-t0,'solved',len(ok),'rooms',len({t['room'] for t in ok}),'errs',sum('err' in t for t in out),
      'median dec',np.median([t['len'] for t in ok]),'sec',np.median([t['sec'] for t in ok]),'frames',np.median([t['fr'] for t in ok]))
