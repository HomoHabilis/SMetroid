import sys,os,pickle,time
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..'))

import numpy as np
from smsolver.policy import *
D=os.path.join(os.environ['SM_DATA'],'')  # working folder: checkpoints/, visits, examples, weights; never in git
NP=int(os.environ.get('SM_CORES') or os.cpu_count())  # emulators to run side by side
class Counting(Player):
    """Adds every emulated frame, failures included, to $SM_DATA/frames.bin: one number per process, their sum is the total so far."""
    slots=None
    def count(self):
        if self.slots is None:
            f=D+'frames.bin'
            if not os.path.exists(f): np.zeros(4096,np.int64).tofile(f)
            self.slots=np.memmap(f,np.int64,'r+')
        return self.slots
    emulated=property(lambda s:int(s.count()[os.getpid()%4096]),lambda s,v:s.count().__setitem__(os.getpid()%4096,v))
def frames(): return int(np.fromfile(D+'frames.bin',np.int64).sum()) if os.path.exists(D+'frames.bin') else 0
_g=None;_V=None
def G():
    global _g
    if _g is None: _g=Counting(arena_mb=900,max_nodes=60000)
    return _g
def V():
    global _V
    if _V is None: _V=pickle.load(open(D+(os.environ.get('SM_VISITS') or 'visits.pkl'),'rb'))
    return _V
def start(t,mut=None):
    g=G(); g.unfreeze(V()[t['visit']]['state']); g.inputs=[]; g.ram[0x9d2]=0
    if mut is not None: mut(g)
    return g
def solve(g,t,seconds,targets=None,**kw):
    n=len(g.inputs)
    kw=dict(dict(t.get('kw') or {},**kw)) if t.get('kw') else kw  # crossings that need weapons bring their own settings
    kw=dict(dict(solutions=3,extra=.5,hurt_seconds=1.5,workers=1,weapons=1,quant=4),**kw)
    walls=kw.pop('walls',True)
    # Wall jumps are a shortcut: look for a way without them first, and use them only if there is none.
    s0=g.save()
    r=g.run_search('door',t['door'],targets=t['targets'],seconds=seconds,**dict(kw,acts=dict(kw.get('acts') or {},walljump=0.0)))
    if not r.found and walls:
        g.load(s0); del g.inputs[n:]
        r=g.run_search('door',t['door'],targets=t['targets'],seconds=seconds,**kw)
    b=np.array(g.inputs[n:],np.uint16)
    return r,b[::4]
def fresh():
    """Pool initializer: search memory is shared between forks, so every worker needs its own."""
    if _g is not None and _g.lib.search_init(900,60000): raise RuntimeError('no memory')
TASKS=os.environ.get('SM_TASKS') or 'tasks.pkl'
# How the teacher plays in stage 2: shots mostly where the way is blocked or an enemy is near, the network choosing some moves.
def goal(t): return dict(goal='door',arg=t['door'],targets=t['targets'],**{k:v for k,v in (t.get('kw') or {}).items() if k in ('weapons','lock_arg')})
AIMED=dict(shoot=0.1,aim=0.1,fight=0.25)
