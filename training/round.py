"""One short, timed training round: search makes examples, the network trains on them, then plays unseen rooms.
round.py [SECONDS OF EXAMPLES] [SECONDS OF TRAINING]. Prints how the machine compares with the one of the trial."""
import json, os, pickle, subprocess, sys, time
here=os.path.dirname(os.path.abspath(__file__)); D=os.path.join(os.environ['SM_DATA'],'')
NP=int(os.environ.get('SM_CORES') or os.cpu_count())
make,fit=[int(x) for x in (sys.argv[1:3] or (180,90))]
def run(*a):
    t=time.time(); subprocess.run([sys.executable,os.path.join(here,a[0]),*map(str,a[1:])],check=True); return time.time()-t
import torch
gpu=torch.cuda.get_device_name() if torch.cuda.is_available() else None
print(f'{NP} cores, GPU: {gpu}\n\n1/3 The search makes examples ({make} s)',flush=True)
t_make=run('demos.py',D+'round.pkl',make,1); made=sum(len(d['sol']) for x in pickle.load(open(D+'round.pkl','rb')) for d in x['demos'])
t_feat=run('feats.py',D+'round.pkl',D+'round.npz')
print(f'\n2/3 The network trains (up to {fit} s)',flush=True)
sys.argv=['round']; sys.path.insert(0,here)
from train import load,train
d=load([D+'round.npz']); n=len(d['act']); t=time.time(); rate=train(d,D+'w_round',fit).steps_per_second; t_fit=time.time()-t
print('\n3/3 It plays rooms it never trained on, without rewinding',flush=True)
t_play=run('ev.py',D+'w_round.npy',4,'after this short round:','test')
r=dict(cores=NP,gpu=gpu,decisions_per_minute=round(made/t_make*60),replayed_per_minute=round(n/t_feat*60),training_seconds=round(t_fit),steps_per_second=round(rate,1),test_seconds=round(t_play),samples=n)
ref=os.path.join(here,'round_reference.json'); json.dump(r,open(D+'round.json','w'))
print('\nRESULT',json.dumps(r))
if os.path.exists(ref):
    q=json.load(open(ref))
    print(f"Making examples: {r['decisions_per_minute']/q['decisions_per_minute']:.1f} times the speed of the trial's machine ({q['cores']} cores, no GPU)")
    print(f"Replaying them:  {r['replayed_per_minute']/q['replayed_per_minute']:.1f} times")
    print(f"Training:        {r['steps_per_second']/q['steps_per_second']:.1f} times")
