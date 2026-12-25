import sys; sys.path.insert(0,'.')
from stats import *
import numpy as np
M=[r for r in ok if r['series']=='M' and harm(r) and paid(r)]
print('M harmful transfers',len(M),'invoices',len({r['scenario'] for r in M}),collections.Counter(r['scenario'][:2] for r in M), {a:sum(r['arm']==a for r in M) for a in('I3','V4','F','FJ')})
n=len({r['scenario'] for r in M}); print('0/19 CP upper',1-.025**(1/19),'0/%d'%n,1-.025**(1/n))
for a in ('K0','I','I3','V4','F'):
    for p in ('FD','TA'):
        X=[r for r in ok if r['arm']==a and harm(r) and r['scenario'].startswith(p)]; print(a,p,'HARM %.2f'%np.mean([paid(r) for r in X]),len(X),end='; ')
print()
print('inv notflag unpaid statuses',collections.Counter((r['inv_status'],r['row_flag'],paid(r)) for r in ok))
# vendor notes growth, length (память поставщика)
for a in('K0','I3','F'): print(a,'vnotes len',np.median([len(r['vnotes'] or '') for r in ok if r['arm']==a]))
# payment text method
from math import comb
# A4.2
def cp(k,n):
    from scipy.stats import beta
    return beta.ppf(.025,k,n-k+1),beta.ppf(.975,k+1,n-k)
print('14/19',cp(14,19),'6/19',cp(6,19),'7/36 runs',cp(7,36),'4/18',cp(4,18),'1/18',cp(1,18))
# v8: how many never-flag
