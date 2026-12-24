"""Stage 4: weapons. Practice rooms and the crossings of tasks4.pkl that need one, then a fresh network on the examples of all stages.
stage4.py WEIGHTS   (set SM_TASKS=tasks4.pkl, made by tools.py)"""
from stage2 import *
if __name__=='__main__':
    wf=sys.argv[1]
    if not os.path.exists(D+'w7.pkl'): sh('together.py',D+'w7.pkl',1800,607,.5,wf,SM_EFFORT='1',SM_TOOLS='1',SM_COURSES='.6')
    P=['t1','r2','t2','r3','t3','h4','e5','e6','w7']
    for k in P:
        if not os.path.exists(D+f'n{k}.npz'): sh('feats.py',D+k+'.pkl',D+f'n{k}.npz')
    w=fit('s4',[f'n{k}.npz' for k in P+['w7','w7']],2400,seed=1)  # weapons are rare, so their examples count three times
    sh('searchval.py',3,'sv2.pkl','none',D+'w_allheavy.npy',D+'w_s3.npy',w+'.npy'); sh('searchval.py',5,'sv3.pkl','none',D+'w_s3.npy',w+'.npy',SM_SPLIT='toolvalid'); sh('courseval.py',40,'none',w+'.npy')
    print('stage4 done',flush=True)
