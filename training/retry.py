"""Learning from rewinds: the network tries several times from the same moment and the best attempt becomes an example. Where all
fail, it goes on from inside a failed attempt; if that fails too, the search shows the way.
retry.py WEIGHTS OUT SECONDS SEED"""
from together import *
def job(a):
    global _w
    t,m,seed,wf=a; t=armed(t,m); r=random.Random(seed); out=[]; tries=wins=asked=0
    try:
        g=G(); g.set_net(np.load(wf)); g=begin(t,m); g.seed=seed%100000*1000; hard='hard' in t
        base=dict(id=t['id'],visit=t['visit'],room=t['room'],door=t['door'],m=m); ref=t['len'] if not hard else 200
        for _ in range(r.randint(0,8)): g.play(0,1)
        for depth in range(4):
            if not alive(g,t): break
            st=g.save(); pre=list(g.inputs); got=[]; lost=[]
            for k in range(6):
                g.load(st); g.aim(**goal(t)); q=g.perform('net',int(min(260,1.3*ref+30)),temp=r.choice([1.0,.8]),seed=r.randint(1,10**8),full=False); tries+=1
                (got if q['won']==1 else lost).append(q)
            wins+=len(got)
            if got:
                q=min(got,key=lambda q:q['n']); g.load(st); s=needed_shots(g,t,q['buttons'],3)
                if s is not None and (lost or r.random()<.4): out.append(dict(base,pre=np.array(pre,np.uint16),sol=s,kind='dagger'))
            elif depth:
                asked+=1; g.load(st); g.inputs=pre[:]; res,s=solve(g,t,6 if hard else 3,walls=False,acts=dict(A,**((t.get('kw') or {}).get('acts') or {})),policy=.6)
                if res.found:
                    g.load(st); s=needed_shots(g,t,s)
                    if s is not None: out.append(dict(base,pre=np.array(pre,np.uint16),sol=s,kind='recover'))
            if not lost: break
            q=r.choice(lost); n=q['n']; cut=max(0,n-r.randint(6,30)) if q['won']==-1 else r.choice([int(np.argmin(q['here'])),r.randint(0,n-1)])
            g.load(st); g.inputs=pre[:]
            for b in q['buttons'][:cut]:
                if not alive(g,t): break
                g.play(int(b),4)
            if len(g.inputs)>6000: break
        return dict(task=t['id'],m=m,demos=out,tries=tries,wins=wins,asked=asked)
    except Exception as e: return dict(task=t['id'],m=m,demos=out,err=repr(e),tries=tries,wins=wins,asked=asked)
if __name__=='__main__':
    wf,out,secs,sd=sys.argv[1],sys.argv[2],float(sys.argv[3]),int(sys.argv[4])
    T=[t for t in pickle.load(open(D+TASKS,'rb')) if t['split']=='train']; r=random.Random(sd); t0=time.time(); res=[]; pend=[]
    if os.environ.get('SM_EFFORT'): W=[.15 if 'hard' in t else (t['fr']/20000)**.5 for t in T]
    else:
        fail=pickle.load(open(wf+'.train1.0.ev','rb')); W=[.08 if 'hard' in t else .15+np.mean([x[0]!=1 for x in fail[t['id']]]) for t in T]
    with Pool(NP,initializer=fresh) as p:
        while True:
            while len(pend)<2*NP and time.time()-t0<secs: pend.append(p.apply_async(job,((r.choices(T,W)[0],0 if r.random()<.5 else r.randint(1,10**6),r.randint(1,10**6),wf),)))
            if not pend: break
            dn=[q for q in pend if q.ready()]
            for q in dn: pend.remove(q); res.append(q.get())
            if not dn: time.sleep(.05)
    pickle.dump(res,open(out,'wb'))
    from collections import Counter
    print('retry',round(time.time()-t0),'s jobs',len(res),'err',sum('err' in x for x in res),[x['err'] for x in res if 'err' in x][:2],'tries',sum(x['tries'] for x in res),'won',round(sum(x['wins'] for x in res)/max(1,sum(x['tries'] for x in res)),3),
      'search asked',sum(x['asked'] for x in res),Counter(d['kind'] for x in res for d in x['demos']),'decisions',sum(len(d['sol']) for x in res for d in x['demos']),flush=True)
