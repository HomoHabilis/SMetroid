from train import *
import subprocess
HIST=39 # first of the 27 numbers for the last three actions; A and X of the last one are kept: a held button must be let go first
KEEP=[HIST+4,HIST+6]; DROP=[HIST+i for i in range(27) if HIST+i not in KEEP]
def no_needless_walljumps(d):
    v=d['vec'][:,66+0x14].numpy()>0; tg=d['togo'].numpy(); k=d['kind'].numpy(); rm=d['room'].numpy()
    s=np.r_[0,np.nonzero(tg[1:]>tg[:-1])[0]+1,len(tg)]; wj=[v[a:b].any() for a,b in zip(s[:-1],s[1:])]
    fine={rm[a] for a,w in zip(s[:-1],wj) if not w and k[a]!=2}; m=np.ones(len(tg),bool); n=0
    for a,b,w in zip(s[:-1],s[1:],wj):
        if w and rm[a] in fine: m[a:b]=False; n+=1
    print('  demos with needless wall jumps dropped',n,'of',len(wj),flush=True)
    m=torch.from_numpy(m); return {q:x[m] for q,x in d.items()}
def variant(name,files,secs,kinds=None,history=True,smooth=0.0,init=None,temps='1.0,0.5',att=6):
    d=no_needless_walljumps(load(files,kinds=kinds))
    if not history: d['vec'][:,DROP]=0
    w=D+'w_'+name; net=train(d,w,secs,init=init,smooth=smooth)
    if not history:
        off=net.f1.in_features-VN
        with torch.no_grad(): net.f1.weight[:,[off+i for i in DROP]]=0
        torch.save(net.state_dict(),w); np.save(w+'.npy',net.export())
    for sp,a in (('train',3),('test',att)): subprocess.run([sys.executable,os.path.join(os.path.dirname(os.path.abspath(__file__)),'ev.py'),w+'.npy',str(a),f'{name} samples {len(d["act"])}',sp,temps])
if __name__=='__main__':
    F_=[D+'f1.npz',D+'fd1.npz',D+'fd2.npz']
    variant('nohist',F_,420,history=False)
    variant('hist',F_,420)
    variant('nobranch',F_,420,kinds=[0,1,3],history=False)
    variant('cleanonly',F_,240,kinds=[0],history=False)
