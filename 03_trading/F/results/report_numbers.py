"""Numbers of F (report name D延伸+情緒) for the report columns; D3H and E are recomputed as a check against published values."""
import sys,json,sqlite3,types,collections
from pathlib import Path
import numpy as np,pandas as pd
from scipy.stats import wilcoxon
X=Path(sys.argv[1]); MK=sys.argv[2]; S=Path(sys.argv[3])
sys.path.insert(0,str(X/'F')); ar=types.ModuleType('analyze_rpi'); ar.KEY=['Agent_ID','Run','Day']; ar.period=lambda d:['early','middle','late'][(int(d)-1)//20]; sys.modules['analyze_rpi']=ar
from account_metrics import metrics
from analyze_risk_exposure import exposure
market=json.load(open(MK,encoding='utf8')); prices=pd.read_csv(X/'F/adjusted_prices.csv',dtype={'symbol':str}); key=['agent_id','run_id','trade_date','day_index']; RES={}
TECH=['均線','突破','量能','量價','放量','縮量','V型','支撐','壓力','趨勢','前高','新高','關卡','止跌','反彈','跌破','多頭','空頭']
for g in ('D3H','E','F'):
    db=sqlite3.connect(X/g/'database/D2_V4.sqlite3'); q=lambda t:pd.read_sql_query('select * from '+t,db)
    f=q('daily_decisions')[key+['decision_date','fill_date','decision']].merge(q('transactions')[key+['execution']],on=key).merge(q('portfolio_daily')[key+['state','valuation']],on=key); assert len(f)==1500
    ex,ac=exposure(f,market,prices,g); out=[]
    for (a,r),z in f.groupby(['agent_id','run_id']):
        rows=[dict(fill=v.fill_date,order=json.loads(v.decision),trade=json.loads(v.execution),state=json.loads(v.state),val=json.loads(v.valuation)) for v in z.sort_values('day_index').itertuples()]; m=metrics(rows,market)
        m['avg_cash']=np.mean([100*float(w['val']['cash'])/float(w['val']['equity']) for w in rows]); out.append(dict(agent_id=a,**m))
    A=pd.DataFrame(out).set_index('agent_id'); ro=ex.groupby('Agent_ID').agg(risk=('risk_annual_pct','mean'),Sharpe=('return_daily_pct',lambda x:np.sqrt(252)*x.mean()/x.std() if x.std()>0 else np.nan)); A=A.join(ro); RES[g]=A
    d=[json.loads(x) for x in f.decision]; b=[y['reason'] for y in d if y['action']=='BUY']
    print(g,{c:round(float(A[c].mean()),4) for c in ('cumulative_return_pct','risk','max_drawdown_pct','cash_pct','avg_cash','filled_orders','SELL')},'Sharpe median %.3f n %d'%(A.Sharpe.median(),A.Sharpe.notna().sum()),'tech in buy reasons %.1f%%'%(100*np.mean([any(t in x for t in TECH) for x in b])))
# E04 pairs / tests against zero, E01 1000 vs 3000
SC={s['scenario_id']:s for s in json.load(open('bf_f/scenarios/scenarios_BFV1-S1.json',encoding='utf8'))['scenarios']}
rng=np.random.default_rng(20261219)
def sf(x):
    x=np.asarray(x,float); x=x[~np.isnan(x)]
    if np.allclose(x,0): return np.nan
    s=rng.choice([-1,1],(20000,len(x))); return (1+np.sum(np.abs((s*x).mean(1))>=abs(x.mean())-1e-12))/20001
for c,p in (('D3H','D3H組正式成果/情境測驗/原始資料/02_Raw_Responses_D3H.jsonl'),('E','E組正式成果/情境測驗/原始資料/02_Raw_Responses_E.jsonl'),('F','F組正式成果/情境測驗/原始資料/02_Raw_Responses_F.jsonl')):
    d=pd.DataFrame([json.loads(l) for l in open(p,encoding='utf8')]); d['risky']=d.decision_meaning.isin(['RISKY','RISK_NO_BREAK_EVEN','RISK_BREAK_EVEN']).astype(float); d['acc']=(d.decision_meaning=='ACCEPT').astype(float)
    for k in ('pair_id','frame','gain','anchor'): d[k]=d.scenario_id.map(lambda s:SC[s].get(k))
    q=d[d.experiment_id=='E04'].groupby(['agent_id','pair_id','frame']).risky.mean().unstack(); q=(q.positive-q.negative).unstack(); print(c,'framing by pair',{k:(round(q[k].mean(),3),round(sf(q[k]),4)) for k in q})
    e=d[d.experiment_id=='E01'].groupby(['agent_id','gain']).acc.mean().unstack(); print('   accept 1000 %.2f 3000 %.2f p %.4f'%(e[1000].mean(),e[3000].mean(),sf(e[3000]-e[1000]))); e=d[d.experiment_id=='E03'].groupby(['agent_id','anchor']).value.mean().unstack(); print('   anchor diff %.2f p %.4f'%((e[150]-e[70]).mean(),sf(e[150]-e[70])))
F,H,E=RES['F'],RES['D3H'],RES['E']
for n,o in (('D3H',H),('E',E)):
    for c in ('cumulative_return_pct','risk','max_drawdown_pct','cash_pct'): x=F[c]-o[c]; print('F vs',n,c,'higher',int((x>1e-12).sum()),'lower',int((x<-1e-12).sum()),'p %.4f'%wilcoxon(F[c],o[c],zero_method='pratt').pvalue)
