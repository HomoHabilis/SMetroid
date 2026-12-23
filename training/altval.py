"""Validation crossings in heavily altered copies of their rooms: a larger sample than the 21 original ones.
altval.py make N   finds N altered copies per crossing that the search can solve;  altval.py WEIGHTS|macros [TRIES] [TEMP]   tests on them"""
from evalp import *
from demos import HEAVY
def solvable(a):
    t,m=a; g=start(t); mutate(m)(g)
    r=g.run_search('door',t['door'],targets=t['targets'],seconds=5,workers=1,weapons=1,quant=4,solutions=2,extra=.3,commit=False)
    return t['id'],m,bool(r.found),r.frames_out//4
if __name__=='__main__':
    T=[t for t in pickle.load(open(D+'tasks2.pkl','rb')) if t['split']=='valid' and 'hard' not in t]; f=D+'altval.pkl'
    if sys.argv[1]=='make':
        J=[(t,HEAVY+5_000_000+100*t['id']+k) for t in T for k in range(int(sys.argv[2]))]
        with Pool(NP,initializer=fresh) as p: S=p.map(solvable,J,chunksize=1)
        by={t['id']:t for t in T}; A=[dict(by[i],id=100*i+k,len=n,m=m) for k,(i,m,ok,n) in enumerate(S) if ok]
        pickle.dump(A,open(f,'wb')); print('altered copies',len(A),'of',len(S),'crossings',len({a['door']+a['visit']*10**6 for a in A}))
    else:
        A=pickle.load(open(f,'rb')); w=None if sys.argv[1]=='macros' else sys.argv[1]; n=int((sys.argv[2:] or [4])[0]); temp=float((sys.argv[3:] or [1])[0]); t0=time.time()
        per=evaluate(A,w,temp=temp,n=n,mut={a['id']:a['m'] for a in A}); pickle.dump(per,open(f'{D}{os.path.basename(sys.argv[1])}.altval{temp}.ev','wb'))
        print('altered validation',os.path.basename(sys.argv[1]),'temp',temp,{k:float(v) for k,v in summary(A,per).items()},round(time.time()-t0),'s',flush=True)
