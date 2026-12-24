"""Practice gaps for the grapple beam that were never used for training: passed without rewinding, and searching needed.
courseval.py GAPS WEIGHTS... ("none": hand-written moves)"""
from together import *
def one(a):
    t,m,wf,k=a; net=wf!='none'; g=begin(t,m)
    if not g.course: return None
    if net: g.set_net(np.load(wf))
    c=far_side(g); s=g.save(); won=rope=0
    for q in range(6):
        g.load(s); g.aim(**c); p=g.perform('net' if net else 'macros',250,seed=k*10+q); won+=p['won']==1; rope+=bool(p['won']==1 and p['vec'][:,105].any())
    g.load(s); g.inputs=[]; g.seed=k*100
    r=g.run_search('region',0,**{x:y for x,y in c.items() if x!='goal'},seconds=8,workers=1,quant=4,solutions=1,extra=0,acts=dict(A,weapon=1,walljump=0),policy=.7*net,commit=False)
    return won/6,rope/6,bool(r.found),r.frames_run
if __name__=='__main__':
    T=[t for t in pickle.load(open(D+TASKS,'rb')) if t['split']=='train' and 'hard' not in t]; r=random.Random(77); J=[]; g=G()
    while len(J)<int(sys.argv[1]):
        t=r.choice(T); m=TOOLS+2*r.randint(2*10**6,3*10**6); g=begin(t,m)
        if g.course: J.append((t,m,len(J)))
    del g
    for w in sys.argv[2:]:
        with Pool(NP,initializer=fresh) as p: R=p.map(one,[(t,m,w,k) for t,m,k in J],chunksize=1)
        print('gaps',os.path.basename(w),len(R),'without rewinding %.0f%%, with the rope %.0f%%'%(100*np.mean([x[0] for x in R]),100*np.mean([x[1] for x in R])),'| search passed',sum(x[2] for x in R),'frames total M',round(sum(x[3] for x in R)/1e6,2),'median',np.median([x[3] for x in R]),flush=True)
