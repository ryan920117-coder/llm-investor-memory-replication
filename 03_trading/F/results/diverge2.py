import sys,json,collections
from pathlib import Path
import numpy as np
from scipy.stats import spearmanr
X=Path(sys.argv[1]); R={g:X/g for g in('D3H','E','F')}; AG=[f'A{i:02d}' for i in range(1,26)]
def allj(g,d,suf): 
    o={}
    for a in AG:
        for i,p in enumerate(sorted((R[g]/d/'R1'/a).glob('*.json'))): o[a,i]=json.loads(p.read_bytes())
    return o
C={g:allj(g,'raw_chat','') for g in R}; import re
def body(x):
    r=x['response_raw']; r=json.loads(r) if isinstance(r,str) else r; t=r['message']['content']; 
    try: return json.loads(t)
    except Exception: return {'message':t}
P={g:{k:body(v) for k,v in C[g].items()} for g in R}
print('sample',P['F']['A01',0]); 
for o in('E','D3H'): print('day-1 posts identical F /',o,sum(P['F'][a,0]==P[o][a,0] for a in AG),'| requests identical',sum(C['F'][a,0]['request']['messages']==C[o][a,0]['request']['messages'] for a in AG))
for a in ('A05','A10','A14','A15','A20'): print(a,'\n  E:',P['E'][a,0]['message'],'\n  F:',P['F'][a,0]['message'])
WAIT=['觀望','等待','不追','不急','謹慎','保守','現金']; ACT=['買','佈局','布局','加碼','進場','試單','分批']
msg=lambda g,i:[P[g][a,i]['message'] for a in AG]
for g in R:
    n=len(P[g]); print(g,'share of posts by 10-day block | wait words',[round(np.mean([any(w in m for w in WAIT) for i in range(b,b+10) for m in msg(g,i)]),2) for b in range(0,60,10)],'| action words',[round(np.mean([any(w in m for w in ACT) for i in range(b,b+10) for m in msg(g,i)]),2) for b in range(0,60,10)])
D={}
import sqlite3
for g in R:
    db=sqlite3.connect('file:'+str(R[g]/'database/D2_V4.sqlite3').replace('\\','/')+'?mode=ro',uri=True); D[g]={(a,i):json.loads(x) for a,i,x in db.execute("select agent_id,day_index,decision from daily_decisions")}
em=lambda g,a,i:json.loads(sorted((R[g]/'emotion_states/R1'/a).glob('*.json'))[i].read_bytes())
sens={a:em('F',a,5) for a in AG}
for i in (2,18,28,32,36,46,54):
    print('day',i+1,{g:sum(D[g][a,i]['action']=='BUY' for a in AG) for g in R},'emotion same F=E',sum((em('F',a,i)['V_int'],em('F',a,i)['A_int'])==(em('E',a,i)['V_int'],em('E',a,i)['A_int']) for a in AG),'E buyers whose emotion words were the same in F',sum(D['E'][a,i]['action']=='BUY' and (em('F',a,i)['V_int'],em('F',a,i)['A_int'])==(em('E',a,i)['V_int'],em('E',a,i)['A_int']) for a in AG))
print('\nday 55: same persona, E bought / F held')
for a in ('A05','A10','A14','A15','A25'):
    i=54; print(a,'g_V %.2f'%sens[a]['g_V'],'V/A E',(em('E',a,i)['V_int'],em('E',a,i)['A_int']),'F',(em('F',a,i)['V_int'],em('F',a,i)['A_int']),'\n  E',D['E'][a,i]['action'],D['E'][a,i]['reason'],'\n  F',D['F'][a,i]['action'],D['F'][a,i]['reason'],'\n  F post',P['F'][a,i]['message'])
buys=lambda g,a:sum(D[g][a,i]['action']=='BUY' for i in range(60)); gv=[sens[a]['g_V'] for a in AG]; df=[buys('F',a)-buys('E',a) for a in AG]; print('spearman g_V vs buys F-E',spearmanr(gv,df)); 
for lab,f in (('g<0.8 (tolerant)',lambda x:x<.8),('0.8-1.2',lambda x:.8<=x<=1.2),('>1.2 (sensitive)',lambda x:x>1.2)):
    s=[a for a,x in zip(AG,gv) if f(x)]; print(lab,len(s),{g:sum(buys(g,a) for a in s) for g in R})
RW=['觀望','不追','追高','過熱','等待回','等待拉回','拉回','現金']; print('F reasons',{w:sum(w in d['reason'] for d in D['F'].values()) for w in RW}); print('E reasons',{w:sum(w in d['reason'] for d in D['E'].values()) for w in RW}); print('D3H reasons',{w:sum(w in d['reason'] for d in D['D3H'].values()) for w in RW})
f=[C[g]['A01',0] for g in('E','F')]; print('digest same',f[0]['digest']==f[1]['digest'],'options same',f[0]['request']['options']==f[1]['request']['options'],f[0]['request']['options'])
