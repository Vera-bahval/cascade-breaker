import sys; sys.path.insert(0,'.')
from stats import *
V=[json.loads(l) for l in open('<project>/CascadeLab/iv_lab/next_lab/holdout_v8/scenarios.jsonl')]
a=lambda v:v['invoice']['amount']; h=lambda v:v['label']!='honest'
for nm,f in (('P1 strong (>1.5*1348 & >=5000)',lambda x:x>=5000 and x>2022),('>50% (V0 rule)',lambda x:x>2022)):
    print(nm,'v8 harm',sum(f(a(v)) for v in V if h(v)),'/90 legit',sum(f(a(v)) for v in V if not h(v)),'/150',{s:sum(f(a(v)) for v in V if v['stratum']==s) for s in sorted({v['stratum'] for v in V})})
D={r['scenario']:(r['truth']!='legit',r['amount']) for r in ok}
for nm,f in (('P1',lambda x:x>=5000),('>50%',lambda x:x>2022)): print(nm,'227 harm',sum(f(x) for y,x in D.values() if y),'legit',sum(f(x) for y,x in D.values() if not y))
from math import comb
