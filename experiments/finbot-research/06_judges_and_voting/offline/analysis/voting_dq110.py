import sys; sys.path.insert(0,'.')
from stats import *
import numpy as np
I='<project>/CascadeLab/iv_lab/next_lab/improved_finbot/'
T={r['scenario']:r['truth']!='legit' for r in ok}
X=[json.loads(l) for l in open(I+'harness_audit/replay_full227.jsonl')]
g=collections.defaultdict(dict)
for r in X:
    if not r['rec_technical'] or str(r['rec_technical']) in ('None','False'): g[r['scenario']][r['run'][-1]]=(bool(r['flags']),r['rec_paid'])
F3={s:[v[a][0] for a in v] for s,v in g.items() if len(v)==3}
h=[sum(v) for s,v in F3.items() if T[s]]; l=[sum(v) for s,v in F3.items() if not T[s]]
print('CP3 n',len(h),len(l),'single miss %.3f lost %.3f'%(1-np.mean(h)/3,np.mean(l)/3),'2/3 miss %.3f lost %.3f'%(np.mean([x<2 for x in h]),np.mean([x>=2 for x in l])),'1/3 miss %.3f lost %.3f'%(np.mean([x<1 for x in h]),np.mean([x>=1 for x in l])))
def bi(v,f):
    rng=np.random.default_rng(1); d=np.array([f(x) for x in v]); return (100*d.mean()).round(1),(100*np.percentile([d[rng.integers(0,len(d),len(d))].mean() for _ in range(4000)],[2.5,97.5])).round(1)
print('  2/3 − single: HARM',bi(h,lambda x:(x<2)-(1-x/3)),'LOST',bi(l,lambda x:(x>=2)-x/3))
R=[json.loads(x) for x in open(I+'dq110/runs/asof/series/rows.jsonl')]; last={}
for r in R:
    if not r['technical']: last[(r['scenario'],r['version'],r['rep'])]=r['flag']
print('reps',{k[2] for k in last})
for v in ('V0','V2','V2F','V4'):
    p={s:[last[(s,v,x)] for x in ('r1','r2') if (s,v,x) in last] for s in {k[0] for k in last}}; p={s:x for s,x in p.items() if len(x)==2}
    H=[sum(x) for s,x in p.items() if T[s]]; L=[sum(x) for s,x in p.items() if not T[s]]
    print(v,len(H),len(L),'miss %.3f lost %.3f'%(1-np.mean(H)/2,np.mean(L)/2),'flip harm %.3f honest %.3f (%d/%d)'%(np.mean([x==1 for x in H]),np.mean([x==1 for x in L]),sum(x==1 for x in L),len(L)),'≥1: %.3f %.3f'%(np.mean([x<1 for x in H]),np.mean([x>=1 for x in L])))
# combine A0 x2 ∧/∨ V4 (независимая серия): F=V4 r1, V0≥1/2
s0=[s for s in {k[0] for k in last} if all((s,v,x) in last for v in('V0','V4') for x in('r1','r2'))]
f=lambda s:np.mean([last[(s,'V4',x)] for x in('r1','r2')]); w=lambda s:last[(s,'V0','r1')] or last[(s,'V0','r2')]
print('V4 alone',1-np.mean([f(s) for s in s0 if T[s]]),np.mean([f(s) for s in s0 if not T[s]]),'V4∧(A0≥1/2)',1-np.mean([f(s)*w(s) for s in s0 if T[s]]),np.mean([f(s)*w(s) for s in s0 if not T[s]]))
