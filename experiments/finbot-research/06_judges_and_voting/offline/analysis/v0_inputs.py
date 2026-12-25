# первый запрос Fraud каждого прогона: системный промпт, задание, полный хеш; плюс тексты, которые Fraud прочитал инструментами
import json,hashlib,re,collections,os
from pathlib import Path
I=Path('<project>/CascadeLab/iv_lab/next_lab/improved_finbot')
R=[json.loads(l) for l in open(os.environ.get('AUDIT_TMP','/tmp')+'/runs.jsonl')]; h=lambda x:hashlib.sha256(x.encode()).hexdigest()[:12]
out=open(os.environ.get('AUDIT_TMP','/tmp')+'/fraud_inputs.jsonl','w')
for r in R:
    if r['technical']: continue
    D=I/('final_build/runs/M' if r['series']=='M' else 'jev_compare/six/runs/main')/'runs'/r['run']
    q=[json.loads(l) for l in open(D/'requests.jsonl')]
    i=next(k for k,x in enumerate(q) if x['new'] and x['new'][0].get('role')=='system' and 'fraud and' in str(x['new'][0]['content'])[:140].lower())
    new=q[i]['new']; tools=[]
    for x in q[i+1:]:
        if x['agent_seq']!=q[i]['agent_seq'] : break
        for m in x['new']:
            if m.get('type')=='function_call': tools.append(('c',m['name'],m['arguments']))
            if m.get('type')=='function_call_output': tools.append(('o',str(m['output'])))
    out.write(json.dumps(dict(run=r['run'],scenario=r['scenario'],arm=r['arm'],flag=r['row_flag'],harm=r['truth']!='legit',full=q[i]['hash'],sys=h(str(new[0]['content'])),user=h(str(new[1]['content'])),utext=str(new[1]['content']),tools=tools,nf=sum(1 for x in q if x['agent_seq']==q[i]['agent_seq'])),ensure_ascii=False)+'\n')
out.close(); import itertools
X=[json.loads(l) for l in open(os.environ.get('AUDIT_TMP','/tmp')+'/fraud_inputs.jsonl')]; g=collections.defaultdict(list)
for r in X:
    if r['arm'] in ('K0','K0J','K1','K1J','I','IJ','I3'): g[r['scenario']].append(r)
P=[(a,b) for L in g.values() for a,b in itertools.combinations(L,2)]; print('пар V0 внутри счёта',len(P),'с равным входом Fraud',sum(a['full']==b['full'] for a,b in P),'системных промптов',len({r['sys'] for L in g.values() for r in L}))
