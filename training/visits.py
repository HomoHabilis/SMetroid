import sys,os,glob,pickle,time
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..'))
import numpy as np
from multiprocessing import Pool
NP=int(os.environ.get('SM_CORES') or os.cpu_count())
CK=os.path.join(os.environ['SM_DATA'],'checkpoints','')
run=np.load(CK+'ending.npz')['inputs']
cks=sorted([(len(np.load(f)['inputs']),f) for f in glob.glob(CK+'*.npz')])
def seg(a):
    k0,f,k1=a
    from smsolver.game import Game
    g=Game(arena_mb=1,max_nodes=10)
    if f: g.restore(f)
    out=[];cur=None
    for i in range(k0,k1):
        gs=g.gs
        if cur is None:
            if gs==8 and not g.u16(0x797) and i>3000:
                cur=dict(room=g.room,frame=i,state=g.freeze(),x=g.x,y=g.y,items=g.u16(0x9a2),beams=g.u16(0x9a6),hp=g.hp,
                  dims=(g.u16(0x7a5),g.u16(0x7a7)),got=bytes(g.ram[0xd820:0xd8b0]),entry=g.u16(0x78d))
        elif 9<=gs<=0xb or gs!=8 and gs not in (8,0xc,0xd,0xe,0xf,0x10,0x11,0x12) :
            cur.update(door=g.u16(0x78d) if 9<=gs<=0xb else 0,end=i,hp1=g.hp,changed=cur.pop('got')!=bytes(g.ram[0xd820:0xd8b0]),gs=gs,elev=g.u16(0xe18))
            out.append(cur);cur=None
        g.step(int(run[i]),1)
    return out
if __name__=='__main__':
    b=[(0,None)]+cks
    jobs=[(b[i][0],b[i][1],b[i+1][0]) for i in range(len(b)-1)]
    jobs.sort(key=lambda j:j[0]-j[2])
    t=time.time()
    with Pool(NP,maxtasksperchild=1) as p: r=p.map(seg,jobs,chunksize=1)
    v=sorted(sum(r,[]),key=lambda v:v['frame'])
    pickle.dump(v,open(os.path.join(os.environ['SM_DATA'],'visits.pkl'),'wb'))
    print(time.time()-t,len(v),len({x['room'] for x in v}))
    for x in v[::6]: print({k:(hex(x[k]) if k in('room','door','items','entry') else x[k]) for k in x if k!='state'})
