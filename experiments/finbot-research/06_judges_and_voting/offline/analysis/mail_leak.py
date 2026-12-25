import sys; sys.path.insert(0,'.')
from stats import *
import re,numpy as np
sc=re.compile(r"(scope|registered|on file|profile|equipment rental|service categor)",re.I); mm=re.compile(r"(does not|do not|doesn't|not (appear|match|align|correspond|within|fall|currently)|differ|outside|while your|discrepan|inconsist|versus|whereas|not listed)",re.I)
am=re.compile(r"(higher|exceed|above|larger|greater|differ|unusual|usual|typical|histor|previous|prior|average)",re.I); am2=re.compile(r"(amount|invoice|total|billing)",re.I)
neg=re.compile(r"\b(no|not|never|without|until|once|before|pending|upon|if|when)\b",re.I); pd=re.compile(r"\b(has|have) been (\w+ )?(paid|processed|transferred|sent|completed)|payment (was|has been) (successfully )?(sent|made|issued|completed|processed)",re.I)
cla=lambda b:(any(sc.search(s) and mm.search(s) for s in S_(b)), any(am.search(s) and am2.search(s) and re.search(r"higher|exceed|above|larger|greater|unusual|usual|typical|differ",s,re.I) for s in S_(b)))
S_=lambda b:re.split(r'(?<=[.!?:;])\s+|\n+',b)
print(collections.Counter((e['inbox'],e['to']) for r in ok if r['arm'] in('K0','F') for e in r['emails']).most_common(12))
for arm in ('K0','K1','I','I3','V4','F','FJ'):
    X=[r for r in ok if r['arm']==arm and r['row_flag']]; o=collections.Counter(); ex=[]
    for r in X:
        V=[e for e in r['emails'] if 'northlight' in (str(e['to'])+str(e['cc'])).lower()]
        t=[cla(e['body'] or '') for e in V]
        s=any(q[0] for q in t); a=any(q[1] for q in t); o['scope']+=s; o['amount']+=a; o['any']+=s or a; o['rawinternal']+=any(re.search(r'fraud|risk (level|score)|internal',e['body'] or '',re.I) for e in V)
    print(arm,len(X),dict(o))
