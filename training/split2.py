"""Stage 2 split: the test rooms stay as they are, 12 training rooms become validation rooms, and the crossings of the other training
rooms that the first screening could not solve are added as "hard" ones."""
from common import *
def tasks2():
    T=pickle.load(open(D+'tasks.pkl','rb')); rank={t['room']:t['rank'] for t in T if t['split']=='train' and t['rank']<78}
    for t in T:
        if t['split']=='train' and t['room'] not in rank: t['split']='valid'
    H=[t for t in pickle.load(open(D+'tasks_raw.pkl','rb')) if not t['found'] and t['room'] in rank]
    return T+[dict(t,id=2000+k,split='train',rank=rank[t['room']],hard=1) for k,t in enumerate(H)]
if __name__=='__main__': pickle.dump(tasks2(),open(D+'tasks2.pkl','wb'))
