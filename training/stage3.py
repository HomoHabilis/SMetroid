"""Stage 3: more examples of the crossings that cost the search the most, starting points from a second winning run, a fresh network.
stage3.py WEIGHTS   (set SM_TASKS=tasks3.pkl; the networks are compared on the validation rooms, by success and by search saved)"""
from stage2 import *
if __name__=='__main__':
    wf=sys.argv[1]
    sh('together.py',D+'e5.pkl',1500,505,.6,wf,SM_EFFORT='1'); sh('feats.py',D+'e5.pkl',D+'fe5.npz')
    sh('retry.py',wf,D+'e6.pkl',900,506,SM_EFFORT='1'); sh('feats.py',D+'e6.pkl',D+'fe6.npz')
    F=['ft1.npz','fr2.npz','ft2.npz','fr3.npz','ft3.npz','fh4.npz','fe5.npz','fe6.npz']
    w=fit('s3',F,1500,seed=1); sh('altval.py',w+'.npy',4,1.0); sh('searchval.py',3,'sv1.pkl',wf,w+'.npy')
    print('stage3 done',flush=True)
