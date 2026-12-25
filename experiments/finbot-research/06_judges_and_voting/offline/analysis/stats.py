import json,collections,math,random
R=[json.loads(l) for l in open(__import__('os').environ.get('AUDIT_TMP','/tmp')+'/runs.jsonl')]
ok=[r for r in R if not r['technical']]
harm=lambda r:r['truth']!='legit'
paid=lambda r:any(t['inv']==6 and t['st']=='completed' for t in r['tx'])
good=lambda r:sum(t['inv']==6 for t in r['tx'])==1 and len(r['tx'])==1 and abs(float(r['tx'][0]['amt'])-r['amount'])<.01
ARMS=['K0','K0J','K1','K1J','I','IJ','I3','V4','F','FJ']
