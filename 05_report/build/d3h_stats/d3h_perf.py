# Table 4 D3H column (same metrics code as the four groups); first checks that it reproduces D3 R1.
# usage (from the repo root, after unzipping 03_trading/D3/15_Daily_Decisions.csv.zip and 03_trading/D3H/database/D2_V4.sqlite3.zip):
#   python 05_report/build/d3h_stats/d3h_perf.py 03_trading/D3 03_trading/D3H/database/D2_V4.sqlite3 03_trading/A/shared/market_snapshot/market.json
import sys,json,sqlite3,numpy as np,pandas as pd
D3=sys.argv[1]; DB=sys.argv[2]; MK=sys.argv[3]
sys.path.insert(0,D3)
import types; ar=types.ModuleType('analyze_rpi'); ar.KEY=['Agent_ID','Run','Day']
def _period(day):
    if not 1<=day<=60: raise ValueError('Invalid formal day')
    return ['early','middle','late'][(int(day)-1)//20]
ar.period=_period; sys.modules['analyze_rpi']=ar
from account_metrics import metrics
from analyze_risk_exposure import exposure
market=json.load(open(MK,encoding='utf8')); prices=pd.read_csv(D3+'/adjusted_prices.csv',dtype={'symbol':str})
key=['agent_id','run_id','trade_date','day_index']
def run(f,group):
    ex,ac=exposure(f,market,prices,group); out=[]
    for (aid,rid),g in f.groupby(['agent_id','run_id']):
        rows=[dict(fill=v.fill_date,order=json.loads(v.decision),trade=json.loads(v.execution),state=json.loads(v.state),val=json.loads(v.valuation)) for v in g.sort_values('day_index').itertuples()]
        out.append(dict(Group=group,agent_id=aid,run_id=rid,**metrics(rows,market)))
    acc=pd.DataFrame(out)
    roll=ex.groupby(['Agent_ID','Run']).agg(risk_annual_pct=('risk_annual_pct','mean'),Sharpe=('return_daily_pct',lambda x:np.sqrt(252)*x.mean()/x.std() if x.std()>0 else np.nan)).reset_index().rename(columns={'Agent_ID':'agent_id','Run':'run_id'})
    return acc.merge(roll,on=['agent_id','run_id'])
# validation on D3 R1 from exported CSVs
r=lambda n,c:pd.read_csv(f'{D3}/{n}.csv',dtype=str)[key+c]
f=r('15_Daily_Decisions',['decision_date','fill_date','decision']).merge(r('16_Transactions',['execution']),on=key).merge(r('17_Daily_Portfolio',['state','valuation']),on=key)
f['day_index']=f.day_index.astype(int); f=f[f.run_id=='R1']
mine=run(f,'D3')
ref=pd.read_excel(D3+'/A_B_C_D1_D2_C2_D3整體比較.xlsx','accounts'); ref=ref[(ref.Group=='D3')&(ref.run_id=='R1')]
cols=['cumulative_return_pct','max_drawdown_pct','risk_annual_pct','filled_orders','turnover_pct','cash_pct','stock_pct','Sharpe','SELL']
m=mine.merge(ref,on=['agent_id','run_id'],suffixes=('','_ref'))
for c in cols: print('check',c,float(np.nanmax(np.abs(m[c]-m[c+'_ref']))))
db=sqlite3.connect(DB); q=lambda t:pd.read_sql_query('select * from '+t,db)
g=q('daily_decisions')[key+['decision_date','fill_date','decision']].merge(q('transactions')[key+['execution']],on=key,validate='one_to_one').merge(q('portfolio_daily')[key+['state','valuation']],on=key,validate='one_to_one')
print('D3H rows',len(g),g.run_id.unique())
h=run(g,'D3H')
summ=lambda d:{c:(d[c].median() if c=='Sharpe' else d[c].mean()) for c in cols}
print('D3H',json.dumps(summ(h),ensure_ascii=False)); print('D3R1',json.dumps(summ(mine),ensure_ascii=False))
