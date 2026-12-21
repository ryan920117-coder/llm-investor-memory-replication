"""Integrity of the downloaded F run: counts, files, hashes, account replay, emotion replay, first divergence from E."""
import sys,json,sqlite3,hashlib,collections
from pathlib import Path
F,E=Path(sys.argv[1]),Path(sys.argv[2]); con=lambda r:sqlite3.connect('file:'+str(r/'database/D2_V4.sqlite3').replace('\\','/')+'?mode=ro',uri=True); db,de=con(F),con(E)
print('db sha256',hashlib.sha256((F/'database/D2_V4.sqlite3').read_bytes()).hexdigest(),db.execute('pragma integrity_check').fetchone()[0])
print({t:db.execute(f'select count(*) from {t}').fetchone()[0] for t in ('daily_decisions','portfolio_daily','transactions','chat_posts','memory_reflections','checkpoints','error_logs')})
print('files',{d:sum(1 for _ in (F/d).rglob('*.json')) for d in ('raw_prompts','raw_responses','raw_chat','raw_reflections','emotion_states')})
j=lambda c,t,k:{(a,i):json.loads(x) for a,i,x in c.execute(f"select agent_id,day_index,{k} from {t} where run_id='R1'")}
dec,tx,st,va=j(db,'daily_decisions','decision'),j(db,'transactions','execution'),j(db,'portfolio_daily','state'),j(db,'portfolio_daily','valuation')
AG=[f'A{i:02d}' for i in range(1,26)]; bad=collections.Counter()
for a in AG:
    for i in range(60):
        v=va[a,i]; eq=float(v['equity']); cash=float(v['cash']); s=st[a,i]
        if abs(float(s['cash'])-cash)>.01: bad['cash']+=1
        if cash<-.01 or any(q<0 for q in s['positions'].values()): bad['negative']+=1
        if i:
            p=st[a,i-1]; t=tx[a,i]; dq={k:s['positions'].get(k,0)-p['positions'].get(k,0) for k in set(s['positions'])|set(p['positions'])}; dq={k:v for k,v in dq.items() if v}
            if dec[a,i]['action']=='HOLD' and (dq or abs(float(s['cash'])-float(p['cash']))>.01): bad['hold moved']+=1
            if t['status']=='FILLED' and dec[a,i]['action']=='BUY' and dq!={dec[a,i]['symbol']:dec[a,i]['quantity']}: bad['fill qty']+=1
print('account problems',dict(bad),'| non-hold',[(a,i+1,dec[a,i]['action'],dec[a,i].get('symbol'),dec[a,i]['quantity'],tx[a,i]['status']) for a in AG for i in range(60) if dec[a,i]['action']!='HOLD'])
# request parity
days=json.loads((F/'history_bars.json').read_bytes())['sim_days']; rd=lambda r,d,a,i:json.loads((r/d/'R1'/a/(days[i]+'.json')).read_bytes())
for f in ('history_bars.json','trading_input_from_workbook.json','adjusted_prices.csv','history.py','05_Baseline_Risk_Profiles.xlsx'): print(f,'same as E' if (F/f).read_bytes()==(E/f).read_bytes() else 'DIFFERENT')
print('options',{json.dumps(rd(F,'raw_prompts',a,i)['options'],sort_keys=True)+rd(F,'raw_prompts',a,i)['model'] for a in AG for i in (0,59)})
def msg(r,a,i): return [m['content'] for m in rd(r,'raw_prompts',a,i)['messages']]
same=[a for a in AG if msg(F,a,0)==msg(E,a,0)]; print('day 1 decision prompts identical to E',len(same))
ch=lambda c:{(a,i):x for a,i,x in c.execute("select agent_id,day_index,post from chat_posts where run_id='R1'")} if 'post' in [x[1] for x in c.execute('pragma table_info(chat_posts)')] else {}
print('chat_posts cols',[x[1] for x in db.execute('pragma table_info(chat_posts)')]); pf,pe=ch(db),ch(de)
if pf: print('day 1 posts identical to E',sum(pf[a,0]==pe[a,0] for a in AG))
dE=j(de,'daily_decisions','decision'); print('day 1 F',collections.Counter((dec[a,0]['action'],dec[a,0].get('symbol')) for a in AG),'E',collections.Counter((dE[a,0]['action'],dE[a,0].get('symbol')) for a in AG))
hist=lambda r:sum('歷史' in ''.join(msg(r,a,30)) for a in AG); emo=lambda r:sum('目前情緒狀態' in ''.join(msg(r,a,30)) for a in AG); print('day 31 prompts with history / emotion: F',hist(F),emo(F),'E',hist(E),emo(E))
