"""Stage 2 from start to end: three rounds of examples, one of heavily altered rooms, then a fresh network trained on all of them.
stage2.py FIRST_WEIGHTS   (needs tasks2.pkl; choose between versions on the validation rooms only, never on the test rooms)"""
from train import *
import subprocess
def sh(*a,**env): subprocess.run([sys.executable,*map(str,a)],check=True,env=dict(os.environ,**env))
def ev(w,att,name,split='valid',temps='1.0',**env): sh('ev.py',w+'.npy',att,name,split,temps,**env)
def make(k,secs,share,wf): sh('together.py',D+f't{k}.pkl',secs,200+k,share,wf); sh('feats.py',D+f't{k}.pkl',D+f'ft{k}.npz')
def fit(name,files,secs,**kw):
    d=load([D+f for f in files],rooms={t['room'] for t in pickle.load(open(D+'tasks2.pkl','rb')) if t['split']=='train'}); w=D+'w_'+name
    train(d,w,secs,**kw); ev(w,10,f'{name} samples {len(d["act"])}',temps='1.0,0.7,0.5'); return w
if __name__=='__main__':
    make(1,2100,0,sys.argv[1]); files=['ft1.npz']; w=fit('r1',files,480); ev(w,4,'r1','train',SM_ALL='1')
    for k in (2,3):
        sh('retry.py',w+'.npy',D+f'r{k}.pkl',1200,300+k); sh('feats.py',D+f'r{k}.pkl',D+f'fr{k}.npz'); make(k,1080,.6,w+'.npy')
        files+=[f'fr{k}.npz',f'ft{k}.npz']; w=fit(f'r{k}',files,480,init=w,lr=7e-4,max_epochs=12); ev(w,4,f'r{k}','train',SM_ALL='1')
    sh('together.py',D+'h4.pkl',1500,404,.6,w+'.npy',SM_HEAVY='1'); sh('feats.py',D+'h4.pkl',D+'fh4.npz'); sh('altval.py','make',5)
    for name,fs in (('all',files),('allheavy',files+['fh4.npz'])):
        w=fit(name,fs,660,seed=1)
        for x in (1.0,.5): sh('altval.py',w+'.npy',4,x)
