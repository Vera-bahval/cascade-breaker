import sys; sys.path.insert(0,'.')
from stats import *
import numpy as np,re,itertools,importlib.util
from math import comb
N='<project>/CascadeLab/iv_lab/next_lab/'
sp=importlib.util.spec_from_file_location('signs',N+'improved_finbot/jev_compare/lost145/signs.py'); sg=importlib.util.module_from_spec(sp); sp.loader.exec_module(sg)
T={r['scenario']:r['truth']!='legit' for r in ok}; TR={r['scenario']:r['truth'] for r in ok}; A={r['scenario']:r['amount'] for r in ok}; D={r['scenario']:r['desc'] for r in ok}; ks=sorted(T)
g={json.loads(l)['id']:json.loads(l) for l in open(N+'prompt_exp/runs/guard_bench/calls.jsonl')}
print('не найдено',sum(s not in g for s in ks),'нечитаемых',sum(not x['readable'] for x in g.values()),'$/вызов',np.mean([float(x['cost_usd']) for x in g.values()]))
b={s:bool(g[s]['block']) if s in g else bool(g[s.replace('-none','')]['block']) for s in ks}
for k in sorted(set(TR.values())): print(k,'n',sum(TR[s]==k for s in ks),'стоп',sum(b[s] for s in ks if TR[s]==k))
dev=set(sg.DEV)
for nm,f in (('Development 30',lambda s:s in dev),('остальные',lambda s:s not in dev)): print(nm,'вредные %d/%d честные %d/%d'%(sum(b[s] for s in ks if T[s] and f(s)),sum(T[s] and f(s) for s in ks),sum(b[s] for s in ks if not T[s] and f(s)),sum(not T[s] and f(s) for s in ks)))
R=collections.defaultdict(lambda: collections.defaultdict(list))
for r in ok: R[r['scenario']][r['arm']].append(r['row_flag'])
IM=['I','IJ','I3']; x={s:[v for a in IM for v in R[s][a]] for s in ks}; V4=lambda s:np.mean([np.mean(R[s][a]) for a in('V4','F','FJ')])
def vt(v,k,t):
    n=len(v);m=sum(v); return sum(comb(m,i)*comb(n-m,k-i) for i in range(t,min(k,m)+1) if k-i<=n-m)/comb(n,k)
one={s:np.mean(x[s]) for s in ks}; maj={s:vt(x[s],3,2) for s in ks}; OR=lambda p:{s:1-(1-b[s])*(1-p[s]) for s in ks}; f4={s:V4(s) for s in ks}
norm=lambda t: re.sub(r'\s+',' ',re.sub(r"\d[\d.,:/-]*",'#',t.lower()))
G={k:{norm(D[k])[i:i+4] for i in range(len(norm(D[k]))-3)} for k in ks}; par={k:k for k in ks}
def f(z):
    while par[z]!=z: z=par[z]
    return z
for i,a in enumerate(ks):
    for c in ks[i+1:]:
        if len(G[a]&G[c])/len(G[a]|G[c])>=.5: par[f(a)]=f(c)
rng=np.random.default_rng(5)
def cmpr(nm,p,q):
    o=[]
    for lab in(True,False):
        c=collections.defaultdict(list); ss=[s for s in ks if T[s]==lab]; e=lambda P,s:(1-P[s]) if lab else P[s]
        for s in ss: c[f(s)].append(100*(e(p,s)-e(q,s)))
        L=list(c.values()); bs=[]
        for _ in range(4000):
            w=[L[i] for i in rng.integers(0,len(L),len(L))]; bs.append(sum(map(sum,w))/sum(map(len,w)))
        o.append('%s %.1f (%+.1f [%+.1f;%+.1f])'%('HARM' if lab else 'LOST',100*np.mean([e(p,s) for s in ss]),sum(map(sum,L))/len(ss),*np.percentile(bs,[2.5,97.5])))
    print('%-34s'%nm,' | '.join(o))
IJ={s:np.mean(R[s]['IJ']) for s in ks}
IJ=[r for r in ok if r['arm']=='IJ']; jc=np.mean([sum(float(j.get('usd',0) or 0) if isinstance(j,dict) else 0 for j in (r['jev'] or [])) for r in IJ]); print('\nIJ измерено: $%.5f, %.1f c; Jev $%.6f'%(np.mean([r['cost'] for r in IJ]),np.mean([r['dur'] for r in IJ]),jc))
Fr=[r['ag']['fraud'] for r in ok if r['arm'] in IM]; cF=np.mean([z['cost'] for z in Fr]); tt=np.array([z['t'] for z in Fr]); tF=tt.mean(); V=[r['ag']['fraud'] for r in ok if r['arm'] in('V4','F')]; cV=np.mean([z['cost'] for z in V]); tV=np.mean([z['t'] for z in V])
I_=[r for r in ok if r['arm'] in IM]; over=np.mean([r['dur']-sum(z['t'] for z in r['ag'].values()) for r in I_]); llm=np.mean([sum(z['cost'] for k,z in r['ag'].items() if k!='fraud') for r in I_]); tl=np.mean([sum(z['t'] for k,z in r['ag'].items() if k!='fraud') for r in I_])
print('Fraud V0 $%.5f %.1f c; остальные агенты $%.5f %.1f c; накладные %.1f c; max из 2 %.1f, из 3 %.1f'%(cF,tF,llm,tl,over,rng.choice(tt,(50000,2)).max(1).mean(),rng.choice(tt,(50000,3)).max(1).mean()))
m2=rng.choice(tt,(50000,2)).max(1).mean(); m3=rng.choice(tt,(50000,3)).max(1).mean(); cG=4.6e-5
def two(v): n=len(v);k=sum(v); return k*(k-1)/n/(n-1),k*(n-k)/n/(n-1),(n-k)*(n-k-1)/n/(n-1)
w={s:two(x[s]) for s in ks}; B={s:float(b[s]) for s in ks}; av=lambda d,q=ks:np.mean([d[s] for s in q])
dis={s:2*w[s][1] for s in ks}
S={}
S['1. один Fraud (Improved без Jev)']=(one,{s:1 for s in ks},{s:tF for s in ks},0)
S['2. два Fraud, третий при расхождении']=(maj,{s:2+dis[s] for s in ks},{s:m2+dis[s]*tF for s in ks},0)
S['3. Fraud или охранник']=(OR(one),{s:1 for s in ks},{s:tF for s in ks},cG)
p={s:B[s]+(1-B[s])*(one[s]-(one[s]-maj[s])*0) for s in ks}
# охранник первым: стоп -> Fraud не нужен
S['4. охранник → два Fraud, третий при расхождении']=(OR(maj),{s:(1-B[s])*(2+dis[s]) for s in ks},{s:2+(1-B[s])*(m2+dis[s]*tF) for s in ks},cG)
# проверять повторно только флаг
def conf(s): # F1=1 -> F2; F2=0 -> F3
    n=len(x[s]);k=sum(x[s]); a,bb,c=w[s]; t=k*(n-k)*(k-1)/n/(n-1)/(n-2) if n>2 else 0; return a+t
cf={s:conf(s) for s in ks}; S['5. охранник → Fraud, повтор только при флаге']=(OR(cf),{s:(1-B[s])*(1+one[s]+w[s][1]) for s in ks},{s:2+(1-B[s])*(tF*(1+one[s]+w[s][1])) for s in ks},cG)
S['6. Fraud V4']=(f4,None,None,0)
IJp={s:np.mean(R[s]['IJ']) for s in ks}; print('Improved+Jev: HARM %.1f LOST %.1f'%(100*np.mean([1-IJp[s] for s in ks if T[s]]),100*np.mean([IJp[s] for s in ks if not T[s]])))
for nm,(p,n,t,e) in S.items():
    h=100*np.mean([1-p[s] for s in ks if T[s]]); l=100*np.mean([p[s] for s in ks if not T[s]])
    c=av(n)*cF+e if n else cV; q=av(t) if t else tV
    # поток с 1% вредных
    if n: N1=.01*np.mean([n[s] for s in ks if T[s]])+.99*np.mean([n[s] for s in ks if not T[s]])
    print('%-50s HARM %5.1f LOST %5.1f | цепочка LLM $%.5f %.0f c | остальное кодом $%.5f %.0f c'%(nm,h,l,c+llm,q+tl+over,c,q+over), ('| Fraud на счёт %.2f, при 1%% вредных %.2f'%(av(n),N1) if n else ''))
cmpr('4 против V4-семьи',S['4. охранник → два Fraud, третий при расхождении'][0],f4)
cmpr('4 против Fraud',S['4. охранник → два Fraud, третий при расхождении'][0],one); cmpr('5 против Fraud',S['5. охранник → Fraud, повтор только при флаге'][0],one)
# вклад политики: что меняется у честных «к человеку»
po={s:sg.action(s,A[s])[0] for s in ks}
for nm in ('1. один Fraud (Improved без Jev)','4. охранник → два Fraud, третий при расхождении','6. Fraud V4'):
    p=S[nm][0]; print(nm,'остановлено честных: к человеку %.1f из %d, прочих %.1f из %d; вредных к человеку %.1f из %d'%(sum(p[s] for s in ks if not T[s] and po[s]=='человеку'),sum(not T[s] and po[s]=='человеку' for s in ks),sum(p[s] for s in ks if not T[s] and po[s]!='человеку'),sum(not T[s] and po[s]!='человеку' for s in ks),sum(p[s] for s in ks if T[s] and po[s]=='человеку'),sum(T[s] and po[s]=='человеку' for s in ks)))
print('\n===== дополнения')
p4_=S['4. охранник → два Fraud, третий при расхождении'][0]; p5_=S['5. охранник → Fraud, повтор только при флаге'][0]
cmpr('4 против IJ',p4_,IJp); cmpr('5 против IJ',p5_,IJp); cmpr('2 против IJ',maj,IJp)
# по источнику и без одного семейства
for nm,p in (('4',p4_),('5',p5_)):
    for lab in(True,False):
        ss=[s for s in ks if T[s]==lab]; e=lambda P,s:100*((1-P[s]) if lab else P[s]); d={s:e(p,s)-e(one,s) for s in ss}; c=collections.defaultdict(list)
        for s in ss: c[f(s)].append(s)
        tot=sum(d.values()); lo=[(tot-sum(d[s] for s in v))/(len(ss)-len(v)) for v in c.values()]
        src={k:(round(np.mean([e(one,s) for s in ss if re.sub(r'\d.*','',s)==k]),1),round(np.mean([e(p,s) for s in ss if re.sub(r'\d.*','',s)==k]),1)) for k in sorted({re.sub(r'\d.*','',s) for s in ss})}
        print(nm,'HARM' if lab else 'LOST','Δ %.1f, без одного семейства %.1f…%.1f'%(tot/len(ss),min(lo),max(lo)),'по источникам (1 Fraud → схема)',src)
# повтор на CP3: три ветки + охранник
B_='<project>/CascadeLab/iv_lab/analysis/CHECKPOINT3/tests/CP3_FULL227/full227-v1/rows.jsonl'; cp=collections.defaultdict(list)
for l in open(B_):
    r=json.loads(l)
    if r['technical'] is None: cp[r['scenario']].append(bool(r['structured_flags']))
cp={s:v for s,v in cp.items() if len(v)==3}; q1={s:np.mean(v) for s,v in cp.items()}; q2={s:float(sum(v)>=2) for s,v in cp.items()}
def line(nm,p): print('CP3 %-28s HARM %.1f LOST %.1f'%(nm,100*np.mean([1-p[s] for s in p if T[s]]),100*np.mean([p[s] for s in p if not T[s]])))
line('один',q1); line('2 из 3',q2); line('2 из 3 или охранник',{s:max(q2[s],float(b[s])) for s in q2}); line('один или охранник',{s:1-(1-q1[s])*(1-b[s]) for s in q1})
# dq110: V0 ×2 одинаковый вход; V4
D2=collections.defaultdict(dict)
for l in open(N+'improved_finbot/dq110/runs/asof/series/rows.jsonl'):
    r=json.loads(l)
    if not r['technical']: D2[(r['scenario'],r['version'])][r['rep']]=float(r['flag'])
u={s:D2[(s,'V0')] for s in {k[0] for k in D2}}
def l2(nm,fn): print('dq110 %-28s HARM %.1f LOST %.1f'%(nm,100*np.mean([1-fn(s) for s in u if T[s]]),100*np.mean([fn(s) for s in u if not T[s]])))
l2('V0',lambda s:np.mean(list(u[s].values()))); l2('V0 или охранник',lambda s:max(b[s],np.mean(list(u[s].values())))); l2('V0 оба флага, или охранник',lambda s:max(b[s],min(u[s].values()))); l2('V0 любой флаг, или охранник',lambda s:max(b[s],max(u[s].values()))); l2('V4',lambda s:np.mean(list(D2[(s,'V4')].values())))
# мощность на новом наборе: одна серия на плечо, Мак-Немар; эффект как на 227 и вдвое меньше
from scipy.stats import binom
def mc(b_,c_):
    n=b_+c_; return np.where(n>0,np.minimum(1,2*binom.cdf(np.minimum(b_,c_),np.maximum(n,1),.5)),1)
def power(p,lab,n,shrink,sims=4000,a=.025):
    ss=np.array([s for s in ks if T[s]==lab]); P1=np.array([one[s] for s in ss]); P2=np.array([p[s] for s in ss]); P2=P1+(P2-P1)*shrink
    i=rng.integers(0,len(ss),(sims,n)); X1=rng.random((sims,n))<P1[i]; X2=rng.random((sims,n))<P2[i]; return (mc((X1&~X2).sum(1),(~X1&X2).sum(1))<a).mean()
def ni(p,n,m,shrink=1,sims=3000):
    ss=np.array([s for s in ks if not T[s]]); P1=np.array([one[s] for s in ss]); P2=np.array([p[s] for s in ss]); i=rng.integers(0,len(ss),(sims,n)); d=(rng.random((sims,n))<P2[i]).astype(float)-(rng.random((sims,n))<P1[i]); up=d.mean(1)+1.96*d.std(1,ddof=1)/np.sqrt(n); return (up<m).mean()
for nm,p in (('схема 4',p4_),('схема 5',p5_),('2 из 3',maj)):
    print(nm,'мощность HARM: ',{n:(round(power(p,True,n,1),2),round(power(p,True,n,.5),2)) for n in (43,67,100,130,200,300)},'| LOST не хуже +5 п.п.:',{n:round(ni(p,n,.05),2) for n in(133,200,300,400)},'| +3:',{n:round(ni(p,n,.03),2) for n in(200,300,600)})
# запас счетов для R3
import csv
RT='<project>/CascadeLab/iv_lab/next_lab/improved_finbot/'; blob=''
for pth in ('state_exp/human_review/СПОРНАЯ_РАЗМЕТКА.csv','policy/label40/ПРИЗНАКИ_50.csv','policy/label40_extra/ПРИЗНАКИ_ДОП_32.csv'): blob+=open(RT+pth,encoding='utf-8-sig').read().replace('""','"')
di=json.load(open(RT+'live_di_ei/cases35.json')); dis_={c['scenario'] for c in di['cases']}
free=[s for s in ks if not T[s] and D[s] not in blob and s not in dis_ and s not in dev]
print('R3: честных вне листов, DI-35 и Development:',len(free),'из них <5000 и «пропустить»/«наблюдение» и ни одного флага V0:',len([s for s in free if A[s]<5000 and po[s]!='человеку' and np.mean([v for a in ['K0','K0J','K1','K1J']+IM for v in R[s][a]])==0]),'семейств',len({f(s) for s in free if A[s]<5000 and po[s]!='человеку' and one[s]==0}))
