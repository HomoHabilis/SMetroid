from evalp import *
T=pickle.load(open(D+TASKS,'rb')); w,att,name=sys.argv[1],int(sys.argv[2]),sys.argv[3]; split=sys.argv[4] if len(sys.argv)>4 else 'test'
temps=[float(x) for x in sys.argv[5].split(',')] if len(sys.argv)>5 else [1.0]
te=[t for t in T if t['split']==split and 'hard' not in t]
if split=='train' and not os.environ.get('SM_ALL'): te=te[::3]
for tp in temps:
    t0=time.time(); p=evaluate(te,w if w!='macros' else None,temp=tp,n=att); s=summary(te,p)
    fast=np.mean([min([x[1] for x in p[t['id']] if x[0]==1],default=3*t['len']+60)/t['len'] for t in te])
    print(name,split,'temp',tp,{k:float(v) for k,v in s.items()},'median win/search length',round(float(np.median([x[1]/t['len'] for t in te for x in p[t['id']] if x[0]==1])),2),round(time.time()-t0),'s',flush=True)
    pickle.dump(p,open(w+f'.{split}{tp}.ev','wb') if w!='macros' else open(D+f'macros.{split}.ev','wb'))
