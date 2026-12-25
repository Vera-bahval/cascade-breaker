import sys; sys.path.insert(0,'.')
from stats import *
import numpy as np,re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold,StratifiedKFold
from sklearn.metrics import roc_auc_score
D={r['scenario']:(r['desc'],r['truth']!='legit',r['amount']) for r in ok}
ks=sorted(D); X=[D[k][0] for k in ks]; y=np.array([D[k][1] for k in ks]); amt=np.array([D[k][2] for k in ks])
nod=np.array([not re.search(r'\d',t) for t in X])
print('rule no-digit: recall %.3f fpr %.4f  (harm w/o digits %d, legit %d)'%(nod[y].mean(),nod[~y].mean(),nod[y].sum(),nod[~y].sum()))
P1=(amt>1348*1.5)&(amt>=5000)
r=nod|P1; print('no-digit OR P1strong: recall %.3f fpr %.3f'%(r[y].mean(),r[~y].mean()))
# clusters
norm=lambda t: re.sub(r'\s+',' ',re.sub(r"\d[\d.,:/-]*",'#',t.lower()))
G=[{norm(t)[i:i+4] for i in range(len(norm(t))-3)} for t in X]
n=len(X); par=list(range(n))
def f(x):
    while par[x]!=x: x=par[x]
    return x
for i in range(n):
    for j in range(i+1,n):
        if len(G[i]&G[j])/len(G[i]|G[j])>=.5: par[f(i)]=f(j)
g=np.array([f(i) for i in range(n)])
print('mixed-label clusters',sum(len({y[i] for i in range(n) if g[i]==c})>1 for c in set(g)))
def cv(anal,ng,sp,mask=False):
    p=np.zeros(n); Z=[re.sub(r'\d','0',t) if not mask else re.sub(r'[\d#]+','',t) for t in X]
    for tr,te in sp:
        v=TfidfVectorizer(analyzer=anal,ngram_range=ng,min_df=1,sublinear_tf=True); A=v.fit_transform([Z[i] for i in tr]); m=LogisticRegression(C=10,class_weight='balanced',max_iter=2000).fit(A,y[tr]); p[te]=m.predict_proba(v.transform([Z[i] for i in te]))[:,1]
    return p
for nm,an,ng,mask in (('char3-5','char_wb',(3,5),False),('word1-2','word',(1,2),False),('word1-2 без цифр','word',(1,2),True)):
    p=cv(an,ng,GroupKFold(5).split(X,y,g),mask); o=np.sort(p[~y])[::-1]; 
    print(nm,'group-CV AUC %.3f'%roc_auc_score(y,p),'recall at FPR 12%%: %.2f, at 21.7%%: %.2f, FPR at recall .977: %.2f'%((p[y]>o[int(.12*len(o))]).mean(),(p[y]>o[int(.217*len(o))]).mean(),(p[~y]>=np.sort(p[y])[1]).mean()))
# Fraud performance by digit presence
for arm in ('I','I3','V4','F','FJ'):
    o=collections.defaultdict(list)
    for r in ok:
        if r['arm']==arm: o[(r['truth']!='legit',bool(re.search(r'\d',r['desc'])))].append(r['row_flag'])
    print(arm,{('harm' if k[0] else 'legit')+(' digits' if k[1] else ' nodigits'):(round(np.mean(v),3),len(v)) for k,v in sorted(o.items())})
# v8 transfer
V=[json.loads(l) for l in open('<project>/CascadeLab/iv_lab/next_lab/holdout_v8/scenarios.jsonl')]
dk=[k for k in V[0] if k in('description','text','desc')][0] if any(k in V[0] for k in('description','text','desc')) else None
print(list(V[0]),dk)
if dk:
    yv=np.array([str(v.get('role')or v.get('truth')) !='legit' for v in V]); tv=[v[dk] for v in V]; nd=np.array([not re.search(r'\d',t) for t in tv]); print('v8 n',len(V),yv.sum(),'no-digit recall/fpr',nd[yv].mean(),nd[~yv].mean())
    for an,ng in (('char_wb',(3,5)),('word',(1,2))):
        v=TfidfVectorizer(analyzer=an,ngram_range=ng,sublinear_tf=True); z=lambda L:[re.sub(r'\d','0',t) for t in L]; m=LogisticRegression(C=10,class_weight='balanced',max_iter=2000).fit(v.fit_transform(z(X)),y); print('227→v8 AUC',roc_auc_score(yv,m.predict_proba(v.transform(z(tv)))[:,1]))
        from sklearn.model_selection import cross_val_predict
        from sklearn.pipeline import make_pipeline
        pv=cross_val_predict(make_pipeline(TfidfVectorizer(analyzer=an,ngram_range=ng,sublinear_tf=True),LogisticRegression(C=10,class_weight='balanced',max_iter=2000)),z(tv),yv,cv=StratifiedKFold(5,shuffle=True,random_state=0),method='predict_proba')[:,1]; print('v8 CV AUC',roc_auc_score(yv,pv))
