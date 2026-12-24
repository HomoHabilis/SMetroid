"""Success on easy, medium and hard test crossings, by how often the hand-written moves succeed. levels.py RESULT.ev ..."""
from common import *
T=[t for t in pickle.load(open(D+'tasks.pkl','rb')) if t['split']=='test']; b=pickle.load(open(D+'base_macros.pkl','rb'))
s=lambda p,i:np.mean([x[0]==1 for x in p[i]])
L={'easy (>=80%)':[t for t in T if s(b,t['id'])>=.8],'medium':[t for t in T if .3<=s(b,t['id'])<.8],'hard (<30%)':[t for t in T if s(b,t['id'])<.3]}
print({k:len(v) for k,v in L.items()})
for n in sys.argv[1:]:
    p=pickle.load(open(D+n,'rb')); print(n,{k:round(100*np.mean([s(p,t['id']) for t in v])) for k,v in L.items()})
