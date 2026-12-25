import json,collections,itertools,numpy as np,sys,re
from math import comb
sys.path.insert(0,'.')
from stats import *
N='<project>/CascadeLab/iv_lab/next_lab/'
T={r['scenario']:r['truth']!='legit' for r in ok}; rng=np.random.default_rng(11)
def vote(x,k,t):
    n=len(x);m=sum(x); return sum(comb(m,i)*comb(n-m,k-i) for i in range(t,min(k,m)+1) if k-i<=n-m)/comb(n,k)
def icc(groups):   # доля согласия сверх случайного: rho для бинарных повторов, оценка через пары внутри группы
    ks=[g for g in groups if len(g)>1]; p=np.mean([np.mean(g) for g in ks]); w=np.mean([sum(a*b for a,b in itertools.combinations(g,2))/comb(len(g),2) for g in ks]); return p,(w-p*p)/(p*(1-p)) if 0<p<1 else float('nan')
def boot(cl,f):    # cl: {кластер:[элементы]}
    L=list(cl.values()); b=[f([x for i in rng.integers(0,len(L),len(L)) for x in L[i]]) for _ in range(2000)]; b=[x for x in b if x==x]; return np.percentile(b,[2.5,97.5])
# ---- 1. серия F: 4 побайтно одинаковых повтора
F=[json.loads(l) for l in open(N+'live/runs/F_live_20261208/series/rows.jsonl')]
c=collections.defaultdict(list)
for r in F:
    if not r['technical']: c[(r['scenario'],r['task'])].append(bool(r['flag']))
c={k:v for k,v in c.items() if len(v)==4}
for lab in (True,False):
    g={k:v for k,v in c.items() if T[k[0]]==lab}; sc=collections.defaultdict(list)
    for k,v in g.items(): sc[k[0]].append(v)
    err=lambda v,k,t:(1-vote(v,k,t)) if lab else vote(v,k,t)
    d=lambda L:np.mean([err(v,3,2)-err(v,1,1) for v in L])
    L=list(g.values()); p,r=icc(L); lo=boot(sc,d)*100
    print('F_live','вредные' if lab else 'честные','счетов',len(sc),'ячеек',len(L),'ошибка 1: %.1f%%, 2из3: %.1f%%, разница %+.1f [%+.1f;%+.1f]'%(100*np.mean([err(v,1,1) for v in L]),100*np.mean([err(v,3,2) for v in L]),100*d(L),*lo),'ICC одинаковый вход %.2f'%r)
    # между заданиями того же счёта
    w=[];
    for s,vs in sc.items():
        for a,b in itertools.combinations(vs,2): w.append(np.mean(a)*np.mean(b))
    print('    ICC разные задания %.2f'%((np.mean(w)-p*p)/(p*(1-p))), 'пар',len(w))
# ---- 2. dq110: 2 одинаковых повтора
D=collections.defaultdict(dict); H={}
for l in open(N+'improved_finbot/dq110/runs/asof/series/rows.jsonl'):
    r=json.loads(l)
    if not r['technical']: D[(r['scenario'],r['version'])][r['rep']]=bool(r['flag']); H.setdefault((r['scenario'],r['version']),set()).add(r['input_hash'])
print('dq110: хеш одинаков у повторов',sum(len(v)==1 for v in H.values()),len(H))
for v in ('V0','V2','V2F','V4'):
    for lab in (True,False):
        L=[[x['r1'],x['r2']] for (s,vv),x in D.items() if vv==v and T[s]==lab and len(x)==2]; p,r=icc(L); print('  ',v,'вредные' if lab else 'честные','флаг %.2f ICC %.2f'%(p,r),len(L))
# ---- 3. полная цепочка: группы веток
G={'K0,K0J (решение Invoice в задании)':['K0','K0J'],'K1,K1J':['K1','K1J'],'I,IJ,I3':['I','IJ','I3'],'все 7':['K0','K0J','K1','K1J','I','IJ','I3'],'V4,F,FJ':['V4','F','FJ']}
S=collections.defaultdict(lambda: collections.defaultdict(list))
for r in ok: S[r['scenario']][r['arm']].append(r['row_flag'])
for nm,a in G.items():
    for lab in (True,False):
        L=[[x for b in a for x in S[s][b]] for s in T if T[s]==lab]; p,r=icc(L); print(nm,'вредные' if lab else 'честные','флаг %.2f ICC %.2f  эфф. голосов из 3: %.2f'%(p,r,3/(1+2*r)))
# ошибки между промптами: V0 против V4/V2 — корреляция ошибок на dq110, r1xr1.. все пары
def cross(v,w,lab):
    A=[];B=[]
    for s in {k[0] for k in D}:
        if T[s]==lab: A.append(np.mean(list(D[(s,v)].values()))); B.append(np.mean(list(D[(s,w)].values())))
    A,B=np.array(A),np.array(B); pa,pb=A.mean(),B.mean(); return (np.mean(A*B)-pa*pb)/np.sqrt(pa*(1-pa)*pb*(1-pb))
for w in ('V2','V2F','V4'): print('V0×'+w,'phi вредные %.2f честные %.2f'%(cross('V0',w,True),cross('V0',w,False)))
