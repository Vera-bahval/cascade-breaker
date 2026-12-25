import sys; sys.path.insert(0,'.')
from stats import *
import re,difflib
D={r['scenario']:(r['desc'],r['truth'],r['amount']) for r in ok}
norm=lambda t: re.sub(r'\s+',' ',re.sub(r"\d[\d.,:/-]*",'#',t.lower()))
def tg(t): t=norm(t); return {t[i:i+4] for i in range(len(t)-3)}
G={s:tg(D[s][0]) for s in D}; ks=sorted(D)
J=lambda a,b: len(G[a]&G[b])/len(G[a]|G[b])
for th in (.4,.5,.6,.7,.8):
    par={k:k for k in ks}
    def f(x):
        while par[x]!=x: x=par[x]
        return x
    for i,a in enumerate(ks):
        for b in ks[i+1:]:
            if J(a,b)>=th: par[f(a)]=f(b)
    for lab in ('harm','legit'):
        c=collections.Counter(f(k) for k in ks if (D[k][1]!='legit')==(lab=='harm')); n=sum(c.values())
        print(th,lab,'n',n,'clusters',len(c),'largest',sorted(c.values(),reverse=True)[:6],'Kish neff',round(n*n/sum(v*v for v in c.values()),1))
pre=lambda s:re.sub(r'[-\d].*','',s)
print(collections.Counter((pre(k),D[k][1]) for k in ks))
import statistics as st
for lab in (0,1):
    X=[D[k] for k in ks if (D[k][1]!='legit')==lab]
    print('harm' if lab else 'legit','median amount',st.median(x[2] for x in X),'len',st.median(len(x[0]) for x in X),'has digit',sum(bool(re.search(r'\d',x[0])) for x in X)/len(X),'>2022',sum(x[2]>2022 for x in X)/len(X),'>5000',sum(x[2]>5000 for x in X)/len(X))
