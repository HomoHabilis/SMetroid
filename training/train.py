"""train(files, rooms, minutes...) -> weights file. Behaviour cloning on demonstrations."""
from common import *
import torch, torch.nn.functional as F
def load(files,rooms=None,kinds=None):
    """Examples of several files in one piece, filled in place because two copies would not fit into memory."""
    zs=[]
    for f in files:
        z=np.load(f); m=np.ones(len(z['act']),bool)
        if rooms is not None: m&=np.isin(z['room'],list(rooms))
        if kinds is not None: m&=np.isin(z['kind'],kinds)
        zs.append((z,m))
    n=sum(int(m.sum()) for _,m in zs); d={}
    for k in ('bits','dist','vec','act','togo','room','kind'):
        for i,(z,m) in enumerate(zs):
            a=z[k][m]
            if k=='bits': a=a.astype(np.uint32).view(np.int32)
            if not i: d[k]=np.empty((n,*a.shape[1:]),a.dtype); at=0
            d[k][at:at+len(a)]=a; at+=len(a)
    return {k:torch.from_numpy(v) for k,v in d.items()}
def train(d,out,seconds=120,init=None,val=None,lr=1e-3,bs=512,wd=1e-2,log=True,max_epochs=30,wt=None,smooth=0.0,seed=0):
    torch.manual_seed(seed); torch.set_num_threads(NP)
    dev='cuda' if torch.cuda.is_available() else 'cpu'; d={k:d[k].to(dev) for k in ('bits','dist','vec','act')}
    net=make_net().to(dev)
    if init: net.load_state_dict(torch.load(init,map_location=dev))
    opt=torch.optim.AdamW(net.parameters(),lr=lr,weight_decay=wd); n=len(d['act']); t0=time.time(); step=0; ls=0;lc=0
    # one-cycle over the planned number of steps, estimated from the first ones
    total=None; best=None
    while True:
        el=time.time()-t0
        if step==40: warm=el  # the first steps are slower than the rest
        if step==140: total=min(140+int(100*(seconds-el)/(el-warm)),max_epochs*n//bs+1)
        if total and step>=total: break
        fr=step/total if total else 0
        for g in opt.param_groups: g['lr']=lr*min(1,(step+1)/200)*(1-fr)**1.0+1e-6
        i=torch.randint(0,n,(bs,),device=dev) if wt is None else torch.multinomial(wt.to(dev),bs,replacement=True)
        lg,v=net(d['bits'][i],d['dist'][i],d['vec'][i].float())
        l=F.cross_entropy(lg,d['act'][i].long(),label_smoothing=smooth)
        opt.zero_grad(); l.backward(); torch.nn.utils.clip_grad_norm_(net.parameters(),1.0); opt.step(); step+=1; ls+=l.detach();lc+=1
        if log and total and step%max(1,total//4)==0:
            print(f'  step {step}/{total} ep {step*bs/n:.1f} loss {float(ls)/lc:.3f}',end=' ');ls=lc=0
            if val is not None: print('val %.3f acc %.3f'%check(net,val),end='')
            print(flush=True)
    rate=step/(time.time()-t0); net=net.cpu(); net.steps_per_second=rate; torch.save(net.state_dict(),out); np.save(out+'.npy',net.export()); return net
def check(net,d,m=20000):
    dev=next(net.parameters()).device
    with torch.no_grad():
        i=torch.randperm(len(d['act']),generator=torch.Generator().manual_seed(0))[:m]; L=A=0
        for j in i.split(1000):
            lg,_=net(d['bits'][j].to(dev),d['dist'][j].to(dev),d['vec'][j].float().to(dev)); a=d['act'][j].long().to(dev); L+=F.cross_entropy(lg,a,reduction='sum').item();A+=(lg.argmax(1)==a).sum().item()
    return L/len(i),A/len(i)
