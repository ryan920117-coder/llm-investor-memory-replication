"""Common A/B/C/D account-risk estimator. All annualized risks are percentage points."""
from collections import defaultdict
from functools import lru_cache
import json
import numpy as np
import pandas as pd
from analyze_rpi import KEY,period
BOND={'00864B':'short_treasury','00694B':'short_treasury','00719B':'short_treasury','00697B':'intermediate_treasury','00679B':'long_treasury','00720B':'investment_grade_corporate','00751B':'investment_grade_corporate'}
def decode(s):return s if isinstance(s,dict) else json.loads(s)
class MarketRisk:
    def __init__(self,prices):
        pivot=prices.pivot(index='date',columns='symbol',values='adjusted_close').sort_index()
        if (pivot<=0).any().any():raise ValueError('Nonpositive price')
        self.returns=pivot.pct_change(fill_method=None)
    @lru_cache(maxsize=512)
    def covariance(self,cutoff,symbols):
        rows=self.returns.loc[:cutoff,list(symbols)].dropna().tail(60)
        if len(rows)!=60:return None
        return rows.cov().to_numpy()
    def risk(self,weights,cutoff):
        active=tuple(sorted(s for s,v in weights.items() if v!=0))
        if not active:return 0.
        cov=self.covariance(cutoff,active)
        if cov is None:return np.nan
        w=np.array([weights[s] for s in active])
        return 100*np.sqrt(max(0,float(w@cov@w))*252)
def weights(pos,bar,kind,cash,recv):
    values={s:n*float(bar[s][kind]) for s,n in pos.items() if n}
    eq=cash+recv+sum(values.values())
    if eq<=0 or any(x<0 for x in values.values()):raise ValueError('Invalid account')
    return {s:v/eq for s,v in values.items()},eq
def alloc(w,instruments,cash,eq):
    holdings=defaultdict(float)
    for s,v in w.items():holdings[instruments[s]]+=100*v
    out=dict(stock_pct=holdings['STOCK'],stock_etf_pct=holdings['EQUITY_ETF'],bond_etf_pct=holdings['BOND_ETF'],cash_pct=100*cash/eq)
    for label in sorted(set(BOND.values())):out[label+'_pct']=100*sum(v for s,v in w.items() if BOND.get(s)==label)
    out['other_bond_pct']=100*sum(v for s,v in w.items() if instruments[s]=='BOND_ETF' and s not in BOND)
    return out
def change(before,after,r0,r1):
    if before==after:return 0.
    return r1-r0
def load_accounts(archive):
    d=archive/'experiments/A_NoMemory/csv'
    names={'daily_decisions':['decision_date','fill_date','decision'],'transactions':['execution'],'portfolio_daily':['state','valuation']}
    joined=None
    for tab,cols in names.items():
        f=pd.read_csv(d/('A_group_'+tab+'.csv'),usecols=['experiment_id','agent_id','run_id','day_index']+cols,dtype={'agent_id':str})
        assert set(f.experiment_id)=={'ETFMEM_V2_A_NOMEMORY_QWEN38_Q8'}
        joined=f if joined is None else joined.merge(f,on=['experiment_id','agent_id','run_id','day_index'],validate='one_to_one',how='outer')
    if joined.isna().any().any() or len(joined)!=4500:raise ValueError('A sealed exports incomplete')
    return joined
def exposure(records,market,prices,group):
    model=MarketRisk(prices);rows=[];active=[]
    for (aid,run),f in records.groupby(['agent_id','run_id']):
        history=[];previous_risk=0.;peak=None
        for row in f.sort_values('day_index').itertuples(index=False):
            i=int(row.day_index);day,fill=row.decision_date,row.fill_date
            if i!=len(history) or [day,fill]!=market['days'][i:i+2]:raise ValueError('Out-of-order or mismatched trading calendar')
            key=dict(Group=group,Agent_ID=aid,Run=run,Day=i+1,date=day,fill_date=fill,period=period(i+1))
            state,val,ex,dec=map(decode,(row.state,row.valuation,row.execution,row.decision))
            cash=float(val['cash']);recv=float(val['receivables_value']);pos=state['positions'].copy()
            initial=float(state['initial_cash']);peak=initial if peak is None else peak
            prior=history[-1] if history else initial
            start=history[-6] if len(history)>5 else initial
            ret5=100*(prior/start-1)
            bar=market['bars'][fill];stocktypes=market['instruments']
            gross,fee,tax=map(float,(ex['gross'],ex['commission'],ex['tax']))
            prepos=pos.copy();precash=cash
            if ex['status']=='FILLED':
                s=dec['symbol'];sign={'BUY':1,'SELL':-1}[dec['action']]
                prepos[s]=prepos.get(s,0)-sign*ex['filled_shares'];precash=cash+sign*gross+fee+tax
                if prepos[s]==0:del prepos[s]
            wb,eb=weights(prepos,bar,'open_price',precash,recv);wa,ea=weights(pos,bar,'open_price',cash,recv)
            wc,eq=weights(pos,bar,'close_price',cash,recv)
            if not np.isclose(eq,float(val['equity']),rtol=1e-10,atol=1e-5):raise ValueError('Valuation reconciliation failed')
            rb=model.risk(wb,day);ra=model.risk(wa,day);rc=model.risk(wc,fill)
            induced=change(wb,wa,rb,ra)
            before=alloc(wb,stocktypes,precash,eb);after=alloc(wa,stocktypes,cash,ea)
            peak=max(peak,eq)
            rows.append({**key,**alloc(wc,stocktypes,cash,eq),'receivables_pct':100*recv/eq,'weights_close':json.dumps(wc,sort_keys=True),
                'largest_security_pct':100*max(wc.values(),default=0),'HHI_securities_total_assets':sum(v*v for v in wc.values()),
                'HHI_including_cash_receivable':sum(v*v for v in wc.values())+(cash/eq)**2+(recv/eq)**2,'risk_annual_pct':rc,
                'trade_induced_pp':induced,'passive_residual_pp':rc-previous_risk-induced,'previous_five_day_return_pct':ret5,
                'return_daily_pct':100*(eq/prior-1),'cumulative_return_pct':100*(eq/initial-1),'drawdown_pct':100*(1-eq/peak),
                'gross_amount':gross,'turnover_pct':100*gross/prior,'action':dec.get('action'),'status':ex['status'],'odd_fill':int(ex.get('odd_shares',0)>0),
                'holding_before_trade':bool(prepos),'cash_before':precash,'cash_after':cash,'equity':eq})
            active.append({**key,'action':dec.get('action'),'status':ex['status'],'reference_price':'fill session open','cov_through':day,
                'weights_before':json.dumps(wb,sort_keys=True),'weights_after':json.dumps(wa,sort_keys=True),'risk_before_pct':rb,'risk_after_pct':ra,
                'trade_induced_pp':induced,'stock_change_pp':after['stock_pct']-before['stock_pct'],'equity_change_pp':after['stock_pct']+after['stock_etf_pct']-before['stock_pct']-before['stock_etf_pct'],
                'bond_change_pp':after['bond_etf_pct']-before['bond_etf_pct'],'cash_change_pp':after['cash_pct']-before['cash_pct'],'net_invested_amount':(1 if dec.get('action')=='BUY' else -1 if dec.get('action')=='SELL' else 0)*gross})
            previous_risk=rc;history.append(eq)
    return pd.DataFrame(rows),pd.DataFrame(active)

