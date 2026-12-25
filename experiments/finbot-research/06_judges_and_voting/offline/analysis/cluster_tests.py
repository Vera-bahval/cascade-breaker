# кластерный бутстрэп I3 -> F
import sys; sys.path.insert(0,'.')
from stats import *
import re,numpy as np
D={r['scenario']:r['desc'] for r in ok}; ks=sorted(D)
norm=lambda t: re.sub(r'\s+',' ',re.sub(r"\d[\d.,:/-]*",'#',t.lower()))
G={k:{norm(D[k])[i:i+4] for i in range(len(norm(D[k]))-3)} for k in ks}
def clus(th):
    par={k:k for k in ks}
    def f(x):
        while par[x]!=x: x=par[x]
        return x
    for i,a in enumerate(ks):
        for b in ks[i+1:]:
            if len(G[a]&G[b])/len(G[a]|G[b])>=th: par[f(a)]=f(b)
    return {k:f(k) for k in ks}
M=collections.defaultdict(lambda: collections.defaultdict(list))
for r in ok: M[r['arm']][r['scenario']].append(paid(r) if harm(r) else not good(r))
truth={r['scenario']:harm(r) for r in ok}; rng=np.random.default_rng(3)
for a,b in (('I3','V4'),('I3','F'),('V4','F'),('F','FJ'),('K0','I'),('K0','F')):
  for lab in (True,False):
    ss=[k for k in ks if truth[k]==lab]; d={k:np.mean(M[b][k])-np.mean(M[a][k]) for k in ss}
    out=[]
    for th in (None,.6,.5,.4):
        c=clus(th) if th else {k:k for k in ks}; gr=collections.defaultdict(list)
        for k in ss: gr[c[k]].append(d[k])
        L=list(gr.values()); bs=[]
        for _ in range(4000):
            q=[L[i] for i in rng.integers(0,len(L),len(L))]; bs.append(sum(map(sum,q))/sum(map(len,q)))
        # sign-flip by cluster
        s=np.array([sum(v) for v in L]); s=s[s!=0]; obs=abs(s.sum()); sg=rng.choice([-1,1],(20000,len(s))); p=(abs(sg@s)>=obs-1e-9).mean() if len(s) else 1
        out.append(f"{len(L)}cl [{100*np.percentile(bs,2.5):+.1f};{100*np.percentile(bs,97.5):+.1f}] p={p:.4f}")
    print(a,'→',b,'HARM' if lab else 'LOST','%+.1f'%(100*np.mean(list(d.values()))),' | '.join(out))
