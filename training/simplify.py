"""simplify.py IN... OUT : take needless button presses out of demonstrations, checking each change in the emulator."""
from common import *
from demos import mutate
from feats import goal_of,TT
from multiprocessing import Pool
import random
A_,B_,X_=0x80,0x8000,0x40; LRUD=0xf00; SH=0x30
def runs(b,mask):
    """Stretches of decisions in which the masked buttons are held unchanged: (from, to, value)."""
    v=b&mask; c=np.r_[0,np.nonzero(v[1:]!=v[:-1])[0]+1,len(b)]
    return [(int(p),int(q),int(v[p])) for p,q in zip(c[:-1],c[1:])]
class Checker:
    def __init__(s,g,d,k): s.g,s.k,s.st,s.tests=g,k,g.save(),0
    def ok(s,b,limit):
        """Decisions needed to reach the goal with these buttons, or 0."""
        s.tests+=1; s.g.load(s.st); s.g.aim(**s.k); q=s.g.perform('given',given=b,full=False)
        return q['n'] if q['won']==1 and q['n']<=limit else 0
def clean(c,b,budget):
    b=np.array(b,np.uint16); n=c.ok(b,len(b))
    if not n: return None
    b=b[:n]
    def attempt(nb):
        nonlocal b
        if c.tests>=budget: return False
        m=c.ok(nb,len(b))
        if m: b=nb[:m]
        return bool(m)
    # whole kinds of presses first, then halves, then single ones
    for mask in (X_,SH,0xc00,A_):
        def drop(rs):
            if not rs or c.tests>=budget: return
            nb=b.copy()
            for p,q,_ in rs: nb[p:q]&=~np.uint16(mask)
            if attempt(nb) or len(rs)==1: return
            h=len(rs)//2; drop(rs[:h]); drop(rs[h:])
        drop([r for r in runs(b,mask) if r[2]])
    # wavering: short changes of direction or dash give way to what was held before or after
    for mask in (0x300,B_):
        i=0
        while c.tests<budget:
            rs=runs(b,mask)
            if i>=len(rs): break
            p,q,v=rs[i]
            if q-p<=4 and len(rs)>1:
                done=False
                for j in (i-1,i+1):
                    if 0<=j<len(rs):
                        nb=b.copy(); nb[p:q]=nb[p:q]&~np.uint16(mask)|np.uint16(rs[j][2])
                        if attempt(nb): done=True; break
                if done: i=max(0,i-1); continue
            i+=1
    return b
def one(ds):
    T=TT(); g=G(); out=[]; key=None
    for d in ds:
        k2=(d['visit'],d['m'],bytes(np.array(d['pre'],np.uint16)))
        if k2==key: g.load(st)
        else:
            g.unfreeze(V()[d['visit']]['state']); g.ram[0x9d2]=0
            if d['m']: mutate(d['m'])(g)
            for b in d['pre']: g.step(int(b),1)
            key,st=k2,g.save()
        k=goal_of(g,d,T)
        if k is None: continue
        c=Checker(g,d,k); b=clean(c,d['sol'],30 if d['kind']!='branch' else 5)
        if b is not None and len(b)>=3: out.append((dict(d,sol=b),len(d['sol']),int((np.array(d['sol'])&X_>0).sum()),int((b&X_>0).sum()),c.tests))
    return out
if __name__=='__main__':
    ins,outp=sys.argv[1:-2],sys.argv[-2]; share=float(sys.argv[-1]); t0=time.time(); r=random.Random(3)
    ds=[d for f in ins for x in pickle.load(open(f,'rb')) for d in x['demos']]
    ds=[d for d in ds if d['kind']!='branch' or r.random()<share]
    ds.sort(key=lambda d:(d['visit'],d['m'],bytes(np.array(d['pre'],np.uint16)))); ch=[ds[i:i+6] for i in range(0,len(ds),6)]; r.shuffle(ch)
    res=[]
    with Pool(NP,initializer=fresh) as p:
        for i,o in enumerate(p.imap_unordered(one,ch)):
            res+=o
            if time.time()-t0>1500: break
            if i%50==49: pickle.dump([dict(demos=[x[0] for x in res])],open(outp,'wb')); print(i+1,'of',len(ch),len(res),round(time.time()-t0),flush=True)
    pickle.dump([dict(demos=[x[0] for x in res])],open(outp,'wb'))
    n0,x0,x1=[sum(x[i] for x in res) for i in (1,2,3)]; n1=sum(len(x[0]['sol']) for x in res)
    print('kept',len(res),'of',len(ds),'decisions',n0,'->',n1,'shots',x0,'->',x1,'tests',np.mean([x[4] for x in res]),round(time.time()-t0),'s',flush=True)
