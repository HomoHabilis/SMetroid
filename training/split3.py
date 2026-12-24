"""Stage 3 split: earlier test, validation and training rooms keep their role. Rooms seen for the first time in the second run are
shared out: a quarter for testing, a seventh for validation, the rest for training. New test crossings get the split "test2"."""
from common import *
import random
if __name__=='__main__':
    T=pickle.load(open(D+'tasks2.pkl','rb')); role={t['room']:t['split'] for t in T}; O=pickle.load(open(D+'tasks_raw2.pkl','rb'))
    new=sorted({t['room'] for t in O}-set(role)); random.Random(11).shuffle(new); a,b=len(new)//4,len(new)//4+len(new)//7
    role.update({r:'test' if i<a else 'valid' if i<b else 'train' for i,r in enumerate(new)}); O.sort(key=lambda t:(t['visit'],t['door'])); N=[]
    for k,t in enumerate(O):
        s=role[t['room']]
        if 'err' in t or not t['found'] and s!='train': continue
        t=dict(t,id=4000+k,split='test2' if s=='test' else s,rank=0,new_room=t['room'] in new)
        if not t['found']: t['hard']=1
        N.append(t)
    pickle.dump(T+N,open(D+'tasks3.pkl','wb'))
    from collections import Counter
    print('crossings',Counter((t['split'],'hard' in t) for t in T+N),'rooms',Counter({r:s for r,s in role.items()}.values()),'new rooms',len(new))
