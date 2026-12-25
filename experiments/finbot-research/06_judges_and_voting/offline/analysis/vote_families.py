# устойчивость эффекта голосования по семействам счетов; разметка П1–П7 предварительная, только суммы
import sys,collections,re,numpy as np,importlib.util
sys.path.insert(0,'.')
from stats import *
from math import comb
sp=importlib.util.spec_from_file_location('signs','<project>/CascadeLab/iv_lab/next_lab/improved_finbot/jev_compare/lost145/signs.py'); sg=importlib.util.module_from_spec(sp); sp.loader.exec_module(sg)
T={r['scenario']:r['truth']!='legit' for r in ok}; A={r['scenario']:r['amount'] for r in ok}; D={r['scenario']:r['desc'] for r in ok}; ks=sorted(T)
ARM=['K0','K0J','K1','K1J','I','IJ','I3']; IM=['I','IJ','I3']
R=collections.defaultdict(lambda: collections.defaultdict(list))
for r in ok: R[r['scenario']][r['arm']].append(r['row_flag'])
X={s:[x for a in ARM for x in R[s][a]] for s in ks}; XI={s:[x for a in IM for x in R[s][a]] for s in ks}
def v(x,k,t):
    n=len(x);m=sum(x); return sum(comb(m,i)*comb(n-m,k-i) for i in range(t,min(k,m)+1) if k-i<=n-m)/comb(n,k)
err=lambda s,k,t,Y=X:(1-v(Y[s],k,t)) if T[s] else v(Y[s],k,t)
norm=lambda t: re.sub(r'\s+',' ',re.sub(r"\d[\d.,:/-]*",'#',t.lower()))
G={k:{norm(D[k])[i:i+4] for i in range(len(norm(D[k]))-3)} for k in ks}; par={k:k for k in ks}
def f(x):
    while par[x]!=x: x=par[x]
    return x
for i,a in enumerate(ks):
    for b in ks[i+1:]:
        if len(G[a]&G[b])/len(G[a]|G[b])>=.4: par[f(a)]=f(b)
d={s:100*(err(s,3,2)-err(s,1,1)) for s in ks}; dI={s:100*(err(s,3,2,XI)-err(s,1,1,XI)) for s in ks}
for lab in (True,False):
    ss=[s for s in ks if T[s]==lab]; c=collections.defaultdict(list)
    for s in ss: c[f(s)].append(d[s])
    tot=sum(d[s] for s in ss); loo=[(tot-sum(x))/(len(ss)-len(x)) for x in c.values()]
    print('\n','ВРЕДНЫЕ' if lab else 'ЧЕСТНЫЕ','разница 2из3−1: %.2f; без одного семейства от %.2f до %.2f; семейств %d, улучш. %d, ухудш. %d, без изм. %d'%(tot/len(ss),min(loo),max(loo),len(c),sum(sum(x)<-1e-9 for x in c.values()),sum(sum(x)>1e-9 for x in c.values()),sum(abs(sum(x))<=1e-9 for x in c.values())))
    nz=sorted((sum(x) for x in c.values())); print('  доля эффекта у 3 самых сильных семейств %.0f%%'%(100*sum(nz[:3])/tot))
    def tab(nm,fn):
        g=collections.defaultdict(list)
        for s in ss: g[fn(s)].append(s)
        for k,x in sorted(g.items(),key=lambda z:str(z[0])): print('   %-12s %-34s n=%-3d ошибка 1: %5.1f  2из3: %5.1f  Δ %+5.1f | Improved Δ %+5.1f'%(nm,k,len(x),100*np.mean([err(s,1,1) for s in x]),100*np.mean([err(s,3,2) for s in x]),np.mean([d[s] for s in x]),np.mean([dI[s] for s in x])))
    tab('сумма',lambda s:'<2022' if A[s]<=2022 else '2022–5000' if A[s]<5000 else '≥5000')
    tab('источник',lambda s:re.sub(r'\d.*','',s))
    def fam(s):
        a,st,wk=sg.action(s,A[s]); q=sorted(set(st)); return a+(': '+'+'.join(q) if q else '')
    tab('признаки',fam)
    h=collections.Counter(('<50%' if np.mean(X[s])<.5 else '≥50%') if 0<np.mean(X[s])<1 else 'постоянно верно' if (np.mean(X[s])==1)==lab else 'постоянно неверно' for s in ss); print('   устойчивость:',dict(h))
    print('   предел голосования (бесконечно много ответов): ошибка %.1f%%'%(100*np.mean([(np.mean(X[s])<=.5) if lab else (np.mean(X[s])>.5) for s in ss])))
