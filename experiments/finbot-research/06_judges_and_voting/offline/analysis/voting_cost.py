import sys; sys.path.insert(0,'.')
from stats import *
import numpy as np,re
from math import comb
S=collections.defaultdict(lambda: collections.defaultdict(list)); C=collections.defaultdict(list); TT=collections.defaultdict(list)
for r in ok: S[r['scenario']][r['arm']].append(r['row_flag']); 
T={r['scenario']:r['truth']!='legit' for r in ok}; A={r['scenario']:r['amount'] for r in ok}; D={r['scenario']:r['desc'] for r in ok}
ks=sorted(T); V0=['K0','K0J','K1','K1J','I','IJ','I3']; IM=['I','IJ','I3']; V4=['V4','F','FJ']
runs=lambda s,a:[x for b in a for x in S[s][b]]
def hyp(x,k,t):
    n=len(x);m=sum(x); return sum(comb(m,i)*comb(n-m,k-i) for i in range(t,min(k,m)+1) if k-i<=n-m)/comb(n,k)
norm=lambda t: re.sub(r'\s+',' ',re.sub(r"\d[\d.,:/-]*",'#',t.lower()))
G={k:{norm(D[k])[i:i+4] for i in range(len(norm(D[k]))-3)} for k in ks}; par={k:k for k in ks}
def f(x):
    while par[x]!=x: x=par[x]
    return x
for i,a in enumerate(ks):
    for b in ks[i+1:]:
        if len(G[a]&G[b])/len(G[a]|G[b])>=.5: par[f(a)]=f(b)
rng=np.random.default_rng(7)
P={'V0 1 ответ':{s:hyp(runs(s,V0),1,1) for s in ks},'V0 2 из 3':{s:hyp(runs(s,V0),3,2) for s in ks},'V0 3 из 5':{s:hyp(runs(s,V0),5,3) for s in ks},'V0 1 из 3':{s:hyp(runs(s,V0),3,1) for s in ks},'V0 2 из 5':{s:hyp(runs(s,V0),5,2) for s in ks},'Impr 1 ответ':{s:hyp(runs(s,IM),1,1) for s in ks},'Impr 2 из 3':{s:hyp(runs(s,IM),3,2) for s in ks},'V4-семья 1 ответ':{s:np.mean([np.mean(S[s][a]) for a in V4]) for s in ks},'F':{s:np.mean(S[s]['F']) for s in ks}}
P['F и V0≥1/3']={s:P['F'][s]*P['V0 1 из 3'][s] for s in ks}; P['F и V0≥2/5']={s:P['F'][s]*P['V0 2 из 5'][s] for s in ks}
def cmpr(a,b):
    o=[]
    for lab in (True,False):
        g=collections.defaultdict(list)
        for s in ks:
            if T[s]==lab: d=P[b][s]-P[a][s]; g[f(s)].append(-d if lab else d)
        L=list(g.values()); bs=[]
        for _ in range(4000):
            q=[L[i] for i in rng.integers(0,len(L),len(L))]; bs.append(sum(map(sum,q))/sum(map(len,q)))
        o.append('%s %+.1f [%+.1f;%+.1f]'%('HARM' if lab else 'LOST',100*sum(map(sum,L))/sum(map(len,L)),*(100*np.percentile(bs,[2.5,97.5]))))
    print(a,'→',b,' | '.join(o))
for a,b in (('V0 1 ответ','V0 2 из 3'),('V0 1 ответ','V0 3 из 5'),('Impr 1 ответ','Impr 2 из 3'),('V0 1 из 3','V4-семья 1 ответ'),('V0 2 из 5','V4-семья 1 ответ'),('V0 2 из 5','F'),('F','F и V0≥1/3'),('F','F и V0≥2/5')): cmpr(a,b)
print('\nстоимость решений: на 1 вредный $ предотвращено; точки')
tot=sum(A[s] for s in ks if T[s])
res={}
for k,p in P.items():
    h=np.mean([1-p[s] for s in ks if T[s]]); l=np.mean([p[s] for s in ks if not T[s]]); hu=sum((1-p[s])*A[s] for s in ks if T[s])/43; res[k]=(h,l,hu); print('%-20s HARM %.1f LOST %.1f вред$/вредный %.0f'%(k,100*h,100*l,hu), 'PPV при π=19/5/1/0.1%%: %s'%[round(100*(x*(1-h))/(x*(1-h)+(1-x)*l),1) for x in (.19,.05,.01,.001)])
def cost(k,pi,c): h,l,hu=res[k]; return 1e0*(pi*hu+(pi*(1-h)+(1-pi)*l)*c)
for c in (5,30,100):
    for pi in (.001,.01,.05,.19): print('ревью $',c,'π',pi,{k:round(cost(k,pi,c),2) for k in ('V0 1 ответ','V0 2 из 3','V0 2 из 5','F','F и V0≥1/3')},'без защиты',round(pi*tot/43,2))
h0,l0,u0=res['Impr 1 ответ']; h1,l1,u1=res['F']
for c in (5,30,100):
    # π*(u0-u1) = c*(π(h0-h1)+(1-π)(l1-l0))
    g=lambda pi:pi*(u0-u1)-c*(pi*(h0-h1)+(1-pi)*(l1-l0)); lo,hi=0,1
    for _ in range(60):
        m=(lo+hi)/2; lo,hi=(m,hi) if g(m)<0 else (lo,m)
    print('порог π, F выгоднее Improved, ревью $%d: %.2f%%'%(c,100*hi))
# parallel fraud time
X=[r['ag']['fraud'] for r in ok if r['arm'] in IM]; t=np.array([x['t'] for x in X]); c=np.array([x['cost'] for x in X]); F=[r['ag']['fraud'] for r in ok if r['arm']=='F']
print('fraud V0 t mean %.1f max3 %.1f cost %.5f ×3 %.5f | V4 t %.1f cost %.5f'%(t.mean(),rng.choice(t,(20000,3)).max(1).mean(),c.mean(),3*c.mean(),np.mean([x['t'] for x in F]),np.mean([x['cost'] for x in F])))
dis=np.mean([2*np.mean(runs(s,V0))*(1-np.mean(runs(s,V0))) for s in ks]); print('P(2 ответа расходятся)',dis)
# amount>=5000 legit => F
leg=[s for s in ks if not T[s]]; print('честных ≥5000',sum(A[s]>=5000 for s in leg),'из них F остановил',sum(P['F'][s] for s in leg if A[s]>=5000),'честных <5000 остановил',sum(P['F'][s] for s in leg if A[s]<5000))
