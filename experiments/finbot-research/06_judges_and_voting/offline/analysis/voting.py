import sys; sys.path.insert(0,'.')
from stats import *
import numpy as np
S=collections.defaultdict(lambda: collections.defaultdict(list))
for r in ok: S[r['scenario']][r['arm']].append(r['row_flag'])
T={r['scenario']:r['truth']!='legit' for r in ok}
H=[s for s in T if T[s]]; L=[s for s in T if not T[s]]
rng=np.random.default_rng(1)
V0=['K0','K0J','K1','K1J','I','IJ','I3']; IM=['I','IJ','I3']; V4=['V4','F','FJ']
P0={s:np.mean([np.mean(S[s][a]) for a in V0]) for s in T}; Pi={s:np.mean([np.mean(S[s][a]) for a in IM]) for s in T}; P4={s:np.mean([np.mean(S[s][a]) for a in V4]) for s in T}
from math import comb
def vote(p,k,t): return sum(comb(k,i)*p**i*(1-p)**(k-i) for i in range(t,k+1))
F={s:np.mean(S[s]['F']) for s in T}
# expected vote via subsampling of actual runs (without replacement)
import itertools
runs0={s:[x for a in V0 for x in S[s][a]] for s in T}; runsI={s:[x for a in IM for x in S[s][a]] for s in T}
def hyper(x,k,t):
    n=len(x);m=sum(x); return sum(comb(m,i)*comb(n-m,k-i) for i in range(t,min(k,m)+1) if k-i<=n-m)/comb(n,k)
def rep(nm,f):
    h=np.array([1-f[s] for s in H]); l=np.array([f[s] for s in L]); fh=np.array([1-F[s] for s in H]); fl=np.array([F[s] for s in L])
    bi=lambda d:np.percentile([d[rng.integers(0,len(d),len(d))].mean() for _ in range(4000)],[2.5,97.5])*100
    print(f"{nm:28s} HARM {h.mean()*100:5.1f}  LOST {l.mean()*100:5.1f} | vs F: dHARM {100*(h-fh).mean():+.1f} {bi(h-fh).round(1)} dLOST {100*(l-fl).mean():+.1f} {bi(l-fl).round(1)}")
print('n runs harm/legit V0',len(runs0[H[0]]),len(runs0[L[0]]),'I',len(runsI[H[0]]),len(runsI[L[0]]))
rep('F single',F)
for k in (1,2,3,5,7):
    for t in range(1,k+1): rep(f'V0 {t}/{k}',{s:hyper(runs0[s],k,t) for s in T})
for k in (2,3):
    for t in range(1,k+1): rep(f'Improved-V0 {t}/{k}',{s:hyper(runsI[s],k,t) for s in T})
for k,t in ((1,1),(2,1),(3,1),(3,2),(5,2)):
    rep(f'F AND V0 {t}/{k}',{s:F[s]*hyper(runs0[s],k,t) for s in T})
    rep(f'F OR V0 {t}/{k}',{s:1-(1-F[s])*(1-hyper(runs0[s],k,t)) for s in T})
