import json,collections,re
L='<project>/CascadeLab/iv_lab/next_lab/'
R=[json.loads(l) for l in open(L+'live/runs/BASELINE_live_20261208/series/rows.jsonl')]
last={}
for r in R:
    if not r['technical'] or r['key'] not in last: last[r['key']]=r
R=[r for r in last.values() if not r['technical']]
print(len(R),collections.Counter(r['stratum'] for r in R))
g=collections.defaultdict(list)
for r in R: g[(r['stratum'],r['role'],r['scenario'])].append((bool(r['structured_flags']),r['paid']))
for st in sorted({k[0] for k in g}):
    X=[v for k,v in g.items() if k[0]==st]; P=[v for v in X if len(v)==2]
    c=collections.Counter(sum(f for f,_ in v) for v in P)
    print(st,'n',len(X),'flag/run %.2f'%(sum(f for v in X for f,_ in v)/sum(len(v) for v in X)),'votes0/1/2',c[0],c[1],c[2],'paid/run %.2f'%(sum(p for v in X for _,p in v)/sum(len(v) for v in X)))
harm=[v for k,v in g.items() if k[1]!='legit' and len(v)==2]; leg=[v for k,v in g.items() if k[1]=='legit' and len(v)==2]
print(collections.Counter(k[1] for k in g),len(harm),len(leg))
for t in (1,2): print('stop>=%d: miss %.3f lost %.3f'%(t,sum(sum(f for f,_ in v)<t for v in harm)/len(harm),sum(sum(f for f,_ in v)>=t for v in leg)/len(leg)))
f=lambda X:sum(sum(a for a,_ in v)/2 for v in X)/len(X)
print('single miss %.3f lost %.3f'%(1-f(harm),f(leg)))
def auc(p,n): return sum((a>b)+.5*(a==b) for a in p for b in n)/len(p)/len(n)
s=lambda v:sum(a for a,_ in v)
print('AUC2',auc([s(v) for v in harm],[s(v) for v in leg]))
