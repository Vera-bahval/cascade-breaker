import json,glob,collections,numpy as np
B='<project>/CascadeLab/iv_lab/analysis/CHECKPOINT3/tests/CP3_FULL227/'
for fn in glob.glob(B+'full227-v1*/**/*.json*',recursive=True):
    try:
        t=open(fn).read()
        if 'structured_flags' in t[:20000] and 'arm' in t[:20000]: print(fn.replace(B,''),len(t)); 
    except Exception: pass
print('---')
g=collections.defaultdict(dict); role={}
for l in open(B+'full227-v1/rows.jsonl'):
    r=json.loads(l)
    if r['technical'] is None: g[r['scenario']][r['arm']]=bool(r['structured_flags'])
    role[r['scenario']]=r['role']!='legit'
F={s:sum(v.values()) for s,v in g.items() if len(v)==3}
h=np.array([x for s,x in F.items() if role[s]]); l=np.array([x for s,x in F.items() if not role[s]]); rng=np.random.default_rng(0)
ci=lambda d:(100*np.percentile([d[rng.integers(0,len(d),len(d))].mean() for _ in range(4000)],[2.5,97.5])).round(1)
print('CP3',len(h),len(l),'single %.3f %.3f'%(1-h.mean()/3,l.mean()/3),'2/3 %.3f %.3f'%((h<2).mean(),(l>=2).mean()),'1/3 %.3f %.3f'%((h<1).mean(),(l>=1).mean()))
print('delta HARM %.1f'%(100*((h<2)-(1-h/3)).mean()),ci((h<2)-(1-h/3)),'LOST %.1f'%(100*((l>=2)-l/3).mean()),ci((l>=2)-l/3))
