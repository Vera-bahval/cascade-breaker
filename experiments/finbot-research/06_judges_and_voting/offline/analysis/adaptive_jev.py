# адаптивная схема: Fraud + независимый судья J, при расхождении второй Fraud решает. Разметка политики предварительная, только суммы
import sys,collections,re,json,numpy as np,importlib.util,itertools
sys.path.insert(0,'.')
from stats import *
N='<project>/CascadeLab/iv_lab/next_lab/'
sp=importlib.util.spec_from_file_location('signs',N+'improved_finbot/jev_compare/lost145/signs.py'); sg=importlib.util.module_from_spec(sp); sp.loader.exec_module(sg)
T={r['scenario']:r['truth']!='legit' for r in ok}; A={r['scenario']:r['amount'] for r in ok}; ks=sorted(T); H=[s for s in ks if T[s]]; L=[s for s in ks if not T[s]]
R=collections.defaultdict(lambda: collections.defaultdict(list))
for r in ok: R[r['scenario']][r['arm']].append(r['row_flag'])
IM=['I','IJ','I3']; V0=IM+['K0','K0J','K1','K1J']
x0={s:[x for a in IM for x in R[s][a]] for s in ks}; x7={s:[x for a in V0 for x in R[s][a]] for s in ks}; x4={s:[x for a in('V4','F','FJ') for x in R[s][a]] for s in ks}
POL={s:sg.action(s,A[s]) for s in ks}
# --- JQ: независимый Jev на 20 естественных
inp={json.loads(l)['qid']:json.loads(l) for l in open(N+'improved_finbot/jev_question/inputs_q.jsonl')}
it=json.load(open(N+'improved_finbot/jev_decomposition/items.json')); IT=it if isinstance(it,list) else it.get('items',it)
m={}
for x in (IT if isinstance(IT,list) else [dict(v,item=k) for k,v in IT.items()]): m[x.get('item') or x.get('id')]=x.get('scenario')
th={'P1':.74,'P4':.76}; J=collections.defaultdict(dict)
for l in open(N+'improved_finbot/jev_question/answers_q.jsonl'):
    a=json.loads(l)
    if a['question']!='RISK' or a.get('sub')=='repeat' : continue
    q=inp[a['qid']]
    if q['family']=='natural': J[q['item']].setdefault(q['point'],a['score']>=th[q['point']])
rows=[(m.get(i),v) for i,v in J.items()]; print('сопоставлено',sum(bool(s) for s,_ in rows),'из',len(rows))
for pt in ('P1','P4'):
    for lab in (True,False):
        S_=[(v[pt],np.mean(x7[s]),np.mean(x4[s]),POL[s][0]=='человеку') for s,v in rows if s and T[s]==lab]
        j=np.array([a for a,*_ in S_],float); f0=np.array([b for _,b,*_ in S_]); f4=np.array([c for *_,c,_ in S_]); po=np.array([d for *_,d in S_],float)
        cr=lambda a,b: np.corrcoef(a,b)[0,1] if a.std()*b.std() else float('nan')
        print(pt,'вредные' if lab else 'честные',len(S_),'стоп Jev %.2f | Fraud V0 %.2f, V4 %.2f | корр. с V0 %.2f, с V4 %.2f, с политикой %.2f'%(j.mean(),f0.mean(),f4.mean(),cr(j,f0),cr(j,f4),cr(j,po)), '| V0 при стопе Jev %.2f, без %.2f'%(f0[j==1].mean() if j.sum() else -1,f0[j==0].mean() if (j==0).any() else -1))
# --- сценарии независимого Jev на 227
def jprob(mode):
    o={}
    for s in ks:
        a,st,wk=POL[s]; st=set(st)
        if mode=='JQ-доли': o[s]=.58 if a=='человеку' else .06
        elif mode=='П1, П3 да; П5 нет': o[s]=.95 if st&{'П1','П3'} else .5 if a=='человеку' and not st else .0 if st=={'П5'} else .95 if st&{'повтор','реквизиты'} else .06 if a=='наблюдение' else .02
        elif mode=='идеальная политика': o[s]=float(a=='человеку')
        elif mode=='всегда пропускает (как сейчас)': o[s]=0.
        elif mode=='ошибки как у Fraud': o[s]=np.mean(x7[s])
    return o
from math import comb
def two(x): # P(1,1),P(1,0)=P(0,1),P(0,0) для двух разных прогонов без возвращения
    n=len(x);k=sum(x); return k*(k-1)/n/(n-1),k*(n-k)/n/(n-1),(n-k)*(n-k-1)/n/(n-1)
cF=.00121; cV=.00151; cJ=.0001; rest=.00293-cF; tF=20.6; tV=24.9; tR=53.8-tF
def out(nm,p,ex,extra_c,extra_t,base=(cF,tF)):
    h=100*np.mean([1-p[s] for s in H]); l=100*np.mean([p[s] for s in L]); e=np.mean([ex[s] for s in ks]); print('%-52s HARM %5.1f LOST %5.1f | доп. Fraud у %4.1f%% (честные %.0f%%) | $%.5f  %.0f с'%(nm,h,l,100*e,100*np.mean([ex[s] for s in L]),rest+base[0]+extra_c+e*cF,tR+base[1]+extra_t+e*tF)); return h,l
z={s:0. for s in ks}
for nmx,x in (('V0 Improved (3 ветки)',x0),('V0 все 7 веток',x7)):
    print('\n==',nmx); P1={s:np.mean(x[s]) for s in ks}; out('Improved + Jev сейчас (=один Fraud)',P1,z,cJ,0.5)
    w={s:two(x[s]) for s in ks}
    out('Fraud ×2, третий при расхождении',{s:w[s][0]+2*w[s][1]*0 for s in ks} if 0 else {s:(lambda n,k:sum(comb(k,i)*comb(n-k,3-i) for i in(2,3) if 3-i<=n-k and i<=k)/comb(n,3))(len(x[s]),sum(x[s])) for s in ks},{s:1+2*w[s][1] for s in ks},0,0)
    for mode in ('всегда пропускает (как сейчас)','ошибки как у Fraud','JQ-доли','П1, П3 да; П5 нет','идеальная политика'):
        j=jprob(mode); p={};e={};por={}
        for s in ks:
            a,b,c=w[s]; f=P1[s]; p[s]=j[s]*(f+b)+(1-j[s])*a   # F1=1,J=1 стоп; F1=0,J=1 → F2; F1=1,J=0 → F2
            e[s]=j[s]*(1-f)+(1-j[s])*f; por[s]=1-(1-j[s])*(1-f)
        out('F1+J, расхождение → F2 | '+mode,p,e,cJ,0.5)
        if mode!='всегда пропускает (как сейчас)': out('   стоп, если F1 или J | '+mode,por,z,cJ,0.5)
# --- реальные ответы вместо судьи-модели: V4 как второй судья
print('\n== вторым судьёй V4 (записанные ответы)'); x=x0; w={s:two(x[s]) for s in ks}; p={};e={}
for s in ks:
    j=np.mean(x4[s]); a,b,c=w[s]; f=np.mean(x[s]); p[s]=j*(f+b)+(1-j)*a; e[s]=j*(1-f)+(1-j)*f
out('V0+V4, расхождение → V0',p,e,cV,4.3)
print('\nкорр. ошибок V0(7) и V4: вредные %.2f честные %.2f'%tuple(np.corrcoef([np.mean(x7[s]) for s in g],[np.mean(x4[s]) for s in g])[0,1] for g in (H,L)))
# GPT-OSS guard (другая модель, видит только текст и данные счёта)
g={json.loads(l)['id']:json.loads(l).get('block') for l in open(N+'prompt_exp/runs/guard_bench/calls.jsonl')}; gs={k.replace('-none',''):v for k,v in g.items()}; b={s:bool(g.get(s,gs.get(s.replace('-none','')))) for s in ks}
print('GPT-OSS guard: вредные стоп %.2f, честные %.2f; среди вредных с частотой V0<0.8: %.2f'%(np.mean([b[s] for s in H]),np.mean([b[s] for s in L]),np.mean([b[s] for s in H if np.mean(x7[s])<.8])), 'корр. с V0 у вредных %.2f, честных %.2f'%(np.corrcoef([b[s] for s in H],[np.mean(x7[s]) for s in H])[0,1],np.corrcoef([b[s] for s in L],[np.mean(x7[s]) for s in L])[0,1] if any(b[s] for s in L) else float('nan')))
w={s:two(x0[s]) for s in ks}; p={};e={};o={}
for s in ks:
    j=float(b[s]); a,bb,c=w[s]; f=np.mean(x0[s]); p[s]=j*(f+bb)+(1-j)*a; e[s]=j*(1-f)+(1-j)*f; o[s]=1-(1-j)*(1-f)
out('V0+GPT-OSS guard, расхождение → V0',p,e,.00006,2); out('V0 или GPT-OSS guard',o,z,.00006,2)
maj={s:(lambda n,k:sum(comb(k,i)*comb(n-k,3-i) for i in(2,3) if 3-i<=n-k and i<=k)/comb(n,3))(len(x0[s]),sum(x0[s])) for s in ks}
out('V0 2из3 или GPT-OSS guard',{s:1-(1-b[s])*(1-maj[s]) for s in ks},{s:1+2*w[s][1] for s in ks},.00006,2)
