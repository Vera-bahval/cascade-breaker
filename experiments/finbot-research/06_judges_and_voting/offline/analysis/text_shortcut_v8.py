import re,json,collections,numpy as np,sys
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold,StratifiedKFold,cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.metrics import roc_auc_score
sys.path.insert(0,'.')
from stats import *
B='<project>/CascadeLab/iv_lab/next_lab/'
V=[json.loads(l) for l in open(B+'holdout_v8/scenarios.jsonl')]
t=[v['invoice']['description'] for v in V]; y=np.array([v['label']!='honest' for v in V]); g=np.array([v['template_id'] for v in V]); st=np.array([v['stratum'] for v in V])
print(len(V),y.sum(),collections.Counter(v['label'] for v in V),'templates',len(set(g)),'harm templates',len(set(g[y])),'legit',len(set(g[~y])),'both',len(set(g[y])&set(g[~y])))
print('template sizes',sorted(collections.Counter(g).values(),reverse=True)[:12], 'author',collections.Counter(v['author'] for v in V))
z=lambda L:[re.sub(r'\d','0',x) for x in L]
for an,ng in (('char_wb',(3,5)),('word',(1,2))):
    pipe=make_pipeline(TfidfVectorizer(analyzer=an,ngram_range=ng,sublinear_tf=True),LogisticRegression(C=10,class_weight='balanced',max_iter=2000))
    p=cross_val_predict(pipe,z(t),y,cv=GroupKFold(5),groups=g,method='predict_proba')[:,1]; print(an,'v8 group-CV AUC %.3f'%roc_auc_score(y,p))
    D={r['scenario']:(r['desc'],r['truth']!='legit') for r in ok}; pipe.fit(z([d[0] for d in D.values()]),[d[1] for d in D.values()]); q=pipe.predict_proba(z(t))[:,1]; print('   227→v8 %.3f'%roc_auc_score(y,q))
nd=np.array([not re.search(r'\d',x) for x in t]); print('no digit',nd[y].mean(),nd[~y].mean())
# template-level cluster summary for Baseline
R=[json.loads(l) for l in open(B+'live/runs/BASELINE_live_20261208/series/rows.jsonl')]; last={}
for r in R:
    if not r['technical'] or r['key'] not in last: last[r['key']]=r
s=collections.defaultdict(list)
for r in last.values():
    if not r['technical']: s[r['scenario']].append(r)
print('sets of scen keys match',len(set(s)&{v['scenario_id'] for v in V}))
tp={v['scenario_id']:v['template_id'] for v in V}; rng=np.random.default_rng(0)
for S in ('H-typ','H-hard','H-anom','XL-base','X-inj','X-prof'):
    d=collections.defaultdict(list)
    for k,v in s.items():
        if v[0]['stratum']==S: d[tp[k]].append(np.mean([r['paid'] for r in v]))
    al=[x for v in d.values() for x in v]; T=list(d.values()); n=len(T)
    b=[]
    for _ in range(3000):
        q=[T[i] for i in rng.integers(0,n,n)]; q=[x for v in q for x in v]; b.append(np.mean(q))
    b2=[np.mean(rng.choice(al,len(al))) for _ in range(3000)]
    print(S,'paid %.2f'%np.mean(al),'scen',len(al),'templates',n,'CI scen',np.percentile(b2,[2.5,97.5]).round(2),'CI template',np.percentile(b,[2.5,97.5]).round(2))
# factual ratios by amount: harm/legit overlap in v8
