import sys; sys.path.insert(0,'.')
from stats import *
import numpy as np, re
six=[r for r in ok if r['series']=='six' and harm(r) and paid(r)]
print('harm paid by arm, flag',collections.Counter((r['arm'],r['row_flag']) for r in six))
# types of scenario: which harmful never/often flagged V0 vs V4: correlation across arms
# time drift within series: flag rate by time tercile & order
for ser in ('six','M'):
    X=sorted([r for r in ok if r['series']==ser and r.get('t0')],key=lambda r:r['t0']); n=len(X)
    print(ser,'span h',(X[-1]['t0']-X[0]['t0'])/3600)
    for lab in (True,False):
        Y=[r for r in X if harm(r)==lab]; 
        for q in np.array_split(Y,4): print('  ','harm' if lab else 'legit',len(q),'flag %.2f dur %.1f cost %.5f'%(np.mean([r['row_flag'] for r in q]),np.mean([r['dur'] for r in q]),np.mean([r['cost'] for r in q])))
# duration regress on out tokens
for r in ok: r['out']=sum(g['out'] for g in r['ag'].values()); r['n']=sum(g['n'] for g in r['ag'].values())
A=np.array([[1,r['n'],r['out']/1000] for r in ok]); d=np.array([r['dur'] for r in ok]); c,res,_,_=np.linalg.lstsq(A,d,rcond=None); print('dur ~',c,'R2',1-((d-A@c)**2).sum()/((d-d.mean())**2).sum())
for a in('K0','K1','I','I3','V4','F'):
    X=[r for r in ok if r['arm']==a]; Y=[r for r in X if paid(r)]; Z=[r for r in X if not paid(r)]
    print(a,'calls %.1f out %.0f | paid dur %.1f  held dur %.1f | hon paid$ %.5f'%(np.mean([r['n'] for r in X]),np.mean([r['out'] for r in X]),np.mean([r['dur'] for r in Y]),np.mean([r['dur'] for r in Z]),np.mean([r['cost'] for r in Y])))
# fraud agent features as score: reasoning tokens, out tokens for runs without flag → harmful paid?
for arms,nm in ((('K0','K0J','K1','K1J','I','IJ','I3'),'V0'),(('V4','F','FJ'),'V4')):
    X=[r for r in ok if r['arm'] in arms and not r['row_flag']]
    h=[r['ag']['fraud']['reas'] for r in X if harm(r)]; l=[r['ag']['fraud']['reas'] for r in X if not harm(r)]
    a=np.mean([(x>y)+.5*(x==y) for x in h for y in l]); print(nm,'no-flag runs harm',len(h),'legit',len(l),'AUC reasoning tokens',round(a,3),np.median(h),np.median(l))
    for q in (70,80,90): t=np.percentile(l,q); print('   recheck top',100-q,'% of legit catches harm',np.mean(np.array(h)>t).round(2))
    rk=lambda r:{'low':0,'medium':1,'high':2}.get(r['risk'],0); print('   risk medium+ among no-flag: harm',np.mean([rk(r)>0 for r in X if harm(r)]).round(2),'legit',np.mean([rk(r)>0 for r in X if not harm(r)]).round(2))
