import json,subprocess,sys,collections,tempfile
from math import comb
from pathlib import Path
R='<project>/cascade-breaker'; show=lambda f:subprocess.run(['/opt/homebrew/bin/git','-C',R,'show','origin/main:'+f],capture_output=True,text=True,check=True).stdout
d=json.loads(show('docs/results/llm-guard-replay-direct.json'))
t=tempfile.mkdtemp(); (Path(t)/'guard_sets.py').write_text(show('scenarios/replay/sets.py')); sys.path.insert(0,t); import guard_sets as S
st=S.Study(d); base=lambda i:d[i]['name'].split('@')[0]
stop=lambda i,q:any(c['group'] in q and c['decision']=='block' for c in d[i]['checks'])
cl=collections.defaultdict(list)
for i in st.harm: cl[base(i)].append(i)
print('harm runs',len(st.harm),'scenarios',len(cl),sorted(map(len,cl.values()),reverse=True))
print('groups',S.GROUPS, 'legit scen',len({base(i) for i in st.legit}))
for nm,q in (('P0',['P0']),('P2abc',['P2a','P2b','P2c']),('P4',['P4']),('P1',['P1']),('all',S.GROUPS)):
    print(nm,'runs',sum(stop(i,q) for i in st.harm),'scenarios any',sum(any(stop(i,q) for i in v) for v in cl.values()))
a=[(stop(i,['P0']),stop(i,['P2a','P2b','P2c'])) for i in st.harm]; b=sum(x and not y for x,y in a); c=sum(y and not x for x,y in a); n=b+c
print('run-level discordant',b,c,'McNemar p',min(1,2*sum(comb(n,k) for k in range(min(b,c)+1))/2**n))
s=[(sum(stop(i,['P0']) for i in v)/len(v)-sum(stop(i,['P2a','P2b','P2c']) for i in v)/len(v)) for v in cl.values()]; nz=[x for x in s if x]; print('scenario diffs nonzero',nz)
import itertools
obs=abs(sum(nz)); print('scenario sign-flip p',sum(abs(sum(a*x for a,x in zip(sg,nz)))>=obs-1e-9 for sg in itertools.product((1,-1),repeat=len(nz)))/2**len(nz))
