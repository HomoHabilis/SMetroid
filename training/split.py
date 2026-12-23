from common import *
from demos import tasks
import random
T=tasks(); rooms=sorted({t['room'] for t in T}); random.Random(7).shuffle(rooms)
k=max(24,len(rooms)//4); test=set(rooms[:k]); order=rooms[k:]
for t in T: t['split']='test' if t['room'] in test else 'train'; t['rank']=-1 if t['room'] in test else order.index(t['room'])
pickle.dump(T,open(D+'tasks.pkl','wb'))
print('tasks',len(T),'rooms',len(rooms),'test rooms',k,'test tasks',sum(t['split']=='test' for t in T),'median len',np.median([t['len'] for t in T]),'d0',np.median([t['d0'] for t in T]))
