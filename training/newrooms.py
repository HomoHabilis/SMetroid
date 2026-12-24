"""Starting points in an altered game (alter/build.py): from the crossing before, Samus walks into the altered room, which the game loads itself.
SM_ROM=ALTERED.sfc newrooms.py BUILD_LOG OUT     then fullgame.py with SM_ROM=ALTERED.sfc SM_VISITS=OUT
BUILD_LOG: what alter.build printed; only rooms with changed terrain are used, each way through a room once."""
from fullgame import *
import re
def enter(i):
    a,b=V()[i],V()[i+1]; g=game(None)
    try:
        g.unfreeze(a['state']); g.inputs=[]; g.seed=1000*i+7; g.share=0; g.tally=[0,0.0,0]
        c=Campaign(g,'/tmp',log=lambda *x,**k:None); c.stocking=True; c.save=lambda tag:None
        if not g.goto_door(a['door'],seconds=8,weapons=c.weapons()).found or g.hp<=0 or g.room!=b['room']: return None
        return dict({k:v for k,v in b.items() if k!='state'},state=g.freeze(),x=g.x,y=g.y,hp=g.hp,visit=i+1)
    except Exception as e: return repr(e)
if __name__=='__main__':
    changed={int(m,16) for m in re.findall(r'^room (\w{4}): \w+ \d+x',open(sys.argv[1]).read(),re.M)}; v=V(); r=random.Random(3); I={}
    for i in r.sample(range(len(v)-1),len(v)-1):
        a,b=v[i],v[i+1]
        if b['room'] in changed and a.get('door') and b.get('door') and b['entry']==a['door']: I.setdefault((b['room'],b['entry'],b['door']),i)
    t0=time.time(); R=[]
    with Pool(NP) as p:
        for x in p.imap_unordered(enter,r.sample(sorted(I.values()),len(I)),chunksize=1):
            R.append(x)
            if len(R)%20==0: print(len(R),'of',len(I),round(time.time()-t0),'s',flush=True)
    ok=[x for x in R if isinstance(x,dict)]; pickle.dump(ok,open(D+sys.argv[2],'wb'))
    print('changed rooms',len(changed),'ways',len(I),'entered',len(ok),'rooms',len({x['room'] for x in ok}),'errors',[x for x in R if isinstance(x,str)][:3],round(time.time()-t0),'s')
