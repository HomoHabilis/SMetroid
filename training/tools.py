"""Crossings that need a weapon: coloured doors, grapple blocks, blocks for super missiles or power bombs. Every exit that a winning
run took is tried with the settings the full solver would use there; those where another weapon than the beam was selected are kept.
tools.py OUT   adds them to the crossings of tasks3.pkl, in the split of their room"""
from common import *
from smsolver.campaign import Campaign
from multiprocessing import Pool
def settings(g,i):
    """What Campaign.step_door would search with, or None if this is no ordinary crossing."""
    v=V()[i]; g.unfreeze(v['state']); g.inputs=[]; c=Campaign(g,'/tmp',log=lambda *a,**k:None); w=c.w; w.note_openings(); room=w.rooms[g.room]
    idx=next((k for k,d in enumerate(room.doors) if d.ptr==v['door']),None)
    if idx is None or room.doors[idx].elevator: return None
    lock,plm,kw=w.lock_cost(room,idx),w.lock(room,idx),dict(weapons=c.weapons(),w_ammo=60.0)
    if lock==w.KILL or plm and w.grey(plm) or lock==500: return None
    if plm: mis=w.key_cost(plm)[0]; kw=dict(kw,lock_arg=int(plm.arg),weapons=c.weapons(not mis or g.u16(0x9c6)<5,plm.id<0xc872),acts=dict(weapon=1.5,shoot=4))
    tg=w.exit_tiles(room,idx); kw=c.ammo_way(tg,kw)
    if kw is None: return None
    tg=g.door_targets(idx)
    return dict(visit=i,room=v['room'],entry=v['entry'],door=v['door'],targets=tg,items=v['items'],d0=0,kw=dict(kw,weapons=int(kw['weapons']))) if len(tg) else None
def one(i):
    try:
        g=G(); t=settings(g,i)
        if not t: return None
        if t['kw']['weapons']&~3==0 and 'lock_arg' not in t['kw']: return dict(t,plain=1)
        g=start(t); s0=g.save(); am=[g.u16(a) for a in (0x9c6,0x9ca,0x9ce)]; r,b=solve(g,t,10,acts=dict(AIMED,**(t['kw'].get('acts') or {})))
        t=dict(t,found=bool(r.found),fr=r.frames_run,sec=r.seconds,len=len(b),sol=b if r.found else None)
        if r.found:
            g.load(s0); g.aim(**goal(t)); q=g.perform('given',given=b); t['replays']=q['won']==1; t['used']=sorted({int(np.argmax(x)) for x in q['vec'][:,94:99] if x.any()}-{0}); t['rope']=bool(q['vec'][:,105].any()); t['spent']=[a-g.u16(k) for a,k in zip(am,(0x9c6,0x9ca,0x9ce))]
        return t
    except Exception as e: return dict(visit=i,err=repr(e))
if __name__=='__main__':
    T=pickle.load(open(D+'tasks3.pkl','rb')); role={t['room']:t['split'].replace('test2','test') for t in T}; I=[i for i,v in enumerate(V()) if v['door']]; t0=time.time(); seen=set(); J=[]
    for i in I:
        v=V()[i]; k=(v['room'],v['entry'],v['door'],v['items'],v['frame']%3)
        if k not in seen: seen.add(k); J.append(i)
    with Pool(NP,initializer=fresh) as p: R=[r for r in p.imap_unordered(one,J,chunksize=2) if r]
    pickle.dump(R,open(D+'tools_raw.pkl','wb')); from collections import Counter
    K=[r for r in R if r.get('found') and r['used']]
    print('tried',len(J),'plain',sum('plain' in r for r in R),'errors',Counter(r['err'] for r in R if 'err' in r),'searched',sum('found' in r for r in R),'solved',sum(bool(r.get('found')) for r in R),'replay fails',sum(not r['replays'] for r in R if r.get('found')),'with a weapon',len(K),round(time.time()-t0),'s')
    print('selected',Counter(str(r['used']) for r in K),'rope',sum(r['rope'] for r in K),'rooms',len({r['room'] for r in K}))
    N=[dict(t,id=6000+k,split={'test':'tooltest','valid':'toolvalid'}.get(role.get(t['room'],'train'),'train'),rank=0,tool=1) for k,t in enumerate(K) if t['replays']]
    print(Counter(t['split'] for t in N)); pickle.dump(T+N,open(D+sys.argv[1],'wb'))
