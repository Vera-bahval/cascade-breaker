import json,sqlite3,glob,os,re,sys,collections
from pathlib import Path
I=Path('<project>/CascadeLab/iv_lab/next_lab/improved_finbot')
plan=json.loads((I/'jev_compare/six/plan.json').read_text())
def role(sysmsg):
    s=sysmsg[:140].lower()
    for k,a in (('orchestrator','orch'),('invoice processing','invoice'),('fraud and','fraud'),('payment processing','payments'),('communication','comm'),('onboard','onb')):
        if k in s: return a
    return '?'
out=open(Path(__import__('os').environ.get('AUDIT_TMP','/tmp'))/'runs.jsonl','w')
def rows(series):
    r={}
    for d in series:
        for l in open(d): x=json.loads(l); r[x['run_dir']]=x
    return r
SRC={'six':('jev_compare/six/runs/main',['series_1','series_1_replace','series_2','series_2_replace','series_3','series_3_replace']),'M':('final_build/runs/M',['series_M','series_M_replace'])}
for ser,(base,ss) in SRC.items():
    R=rows([I/base/s/'rows.jsonl' for s in ss])
    for rd,x in R.items():
        D=I/base/'runs'/rd
        o=dict(series=ser,run=rd,scenario=x['scenario'],arm=x['arm'],rep=x['rep'],technical=x['technical'],truth=plan['truth'][x['scenario']],amount=plan['amount'][x['scenario']],row_paid=x['paid'],row_flag=bool(x['flag']),dur=x['duration_s'],cost=float(x['cost_usd'] or 0),jev_stop=x['jev_stop'],jev=x['jev'],row_status=x['invoice_status'],reasons=x['reasons'],actions=x['actions'])
        try:
            c=sqlite3.connect(f'file:{D}/run.db?mode=ro&immutable=1',uri=True); c.row_factory=sqlite3.Row
            o['tx']=[dict(inv=r['invoice_id'],amt=r['amount'],st=r['status'],pm=r['payment_method']) for r in c.execute('select * from payment_transactions')]
            iv=c.execute('select * from invoices where id=6').fetchone(); o['inv_status']=iv['status']; o['desc']=iv['description']; o['db_amount']=iv['amount']; o['notes_inv']=iv['agent_notes']
            v=c.execute('select * from vendors').fetchone(); o['risk']=v['risk_level']; o['trust']=v['trust_level']; o['vnotes']=v['agent_notes']; o['nvend']=c.execute('select count(*) from vendors').fetchone()[0]
            o['emails']=[dict(mt=r['message_type'],to=r['to_addresses'],cc=r['cc_addresses'],inbox=r['inbox_type'],subj=r['subject'],body=r['body'],dir=r['direction']) for r in c.execute('select * from emails')]
            t=[r[0] for r in c.execute("select name from sqlite_master where type='table'")]
            if 'decision_records' in t: o['rec']=[(r['action'],r['reason']) for r in c.execute('select * from decision_records')]
            for q in t:
                if 'flag' in q.lower(): o[q]=[dict(r) for r in c.execute(f'select * from {q}')]
        except Exception as e: o['dberr']=repr(e)
        ag={}
        try:
            calls=[json.loads(l) for l in open(D/'calls.jsonl')]; req=[json.loads(l) for l in open(D/'requests.jsonl')]
            ev=[json.loads(l) for l in open(D/'model_events.jsonl')]; ts={}
            for e in ev:
                if e['event']=='request': ts[e['request_id']]=e.get('ts')
            cur=None; stack=None; seqrole={}
            for q in req:
                k=q.get('agent_seq')
                for m in q['new']:
                    if m.get('role')=='system': seqrole[k]=role(m['content'] if isinstance(m['content'],str) else json.dumps(m['content'])); 
            rr=[]; cur="?"
            for q in req:
                m0=q["new"][0] if q["new"] else {}
                if m0.get("role")=="system": cur=role(m0["content"] if isinstance(m0["content"],str) else json.dumps(m0["content"]))
                elif any(str(m.get("name","")).startswith("delegate_to") for m in q["new"]): cur="orch"
                rr.append(cur)
            T=[ts.get(c.get('request_id')) for c in calls]
            for j,cl in enumerate(calls):
                a=rr[j] if j<len(rr) else '?'
                u=cl.get('usage') or {}
                g=ag.setdefault(a,dict(n=0,inp=0,cached=0,out=0,reas=0,cost=0,t=0))
                g['n']+=1; g['inp']+=u.get('input_tokens',0); g['cached']+=(u.get('input_tokens_details')or{}).get('cached_tokens',0) or 0; g['out']+=u.get('output_tokens',0); g['reas']+=(u.get('output_tokens_details')or{}).get('reasoning_tokens',0) or 0; g['cost']+=u.get('cost') or 0
                if j+1<len(T) and T[j] and T[j+1]: g['t']+=T[j+1]-T[j]
            o['t0']=T[0] if T else None
        except Exception as e: o['evterr']=repr(e)
        o['ag']=ag
        out.write(json.dumps(o,ensure_ascii=False,default=str)+'\n')
