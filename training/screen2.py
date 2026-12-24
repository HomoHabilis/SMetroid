"""Stage 3 starting points: adds the room entrances of a second winning run to visits.pkl and tries their crossings.
screen2.py SECOND_VISITS.pkl   writes tasks_raw2.pkl; crossings with an entrance, exit and equipment already known are left out."""
from common import *
from screen import one
from multiprocessing import Pool
import random,shutil
if __name__=='__main__':
    old=pickle.load(open(D+'visits.pkl','rb')); old=[v for v in old if not v.get('second')]; new=[dict(v,second=1) for v in pickle.load(open(sys.argv[1],'rb'))]
    pickle.dump(old+new,open(D+'visits.pkl.new','wb')); os.replace(D+'visits.pkl.new',D+'visits.pkl'); n0=len(old); del old,new
    g=G(); T=[]; seen={(t['room'],t['entry'],t['door'],t['items']) for t in pickle.load(open(D+'tasks_raw.pkl','rb'))}; per={}; r=random.Random(3); order=list(range(n0,len(V()))); r.shuffle(order)
    for i in order:
        v=V()[i]
        if v['room'] in (0xdf45,0xdf8d,0xdfd7,0xe021,0xe06b,0xe0b5): continue
        g.unfreeze(v['state']); R=g.map.room(v['room'])
        if g.u16(0x7a5)*g.u16(0x7a7)==0: continue
        for idx,d in enumerate(R.doors):
            key=(v['room'],v['entry'],d.ptr,v['items']); k=key[::2][0],d.ptr
            if not d.dest or d.elevator or key in seen or per.get(k,0)>=3 or per.get(v['room'],0)>=8: continue
            tg=g.door_targets(idx)
            if not len(tg): continue
            g.aim('door',d.ptr,tg); q=g.perform('macros',1,full=False); h=float(q['here'][0]) if q['n'] else 0
            if not 12<=h<1500: continue
            seen.add(key); per[k]=per.get(k,0)+1; per[v['room']]=per.get(v['room'],0)+1
            T.append(dict(visit=i,room=v['room'],entry=v['entry'],door=d.ptr,targets=tg,d0=h,items=v['items']))
    print('crossings to try',len(T),'rooms',len({t['room'] for t in T}),flush=True); t0=time.time(); out=[]; r.shuffle(T)
    with Pool(NP,initializer=fresh) as p:
        for o in p.imap_unordered(one,T,chunksize=1):
            out.append(o)
            if len(out)%60==0: pickle.dump(out,open(D+'tasks_raw2.pkl','wb')); print(len(out),sum(bool(t['found']) for t in out),round(time.time()-t0),flush=True)
    pickle.dump(out,open(D+'tasks_raw2.pkl','wb')); print('done',len(out),'solved',sum(bool(t['found']) for t in out),'errors',sum('err' in t for t in out),round(time.time()-t0),flush=True)
