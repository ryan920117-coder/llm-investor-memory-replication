"""Behavioral outcomes and paired, agent-level inference conditional on one market path."""
import numpy as np
import pandas as pd
from analyze_rpi import KEY,directions
def safe_mean(series):
    return series.mean() if len(series) and series.notna().all() else np.nan
def summary(ex,active):
    joined=ex.merge(active[KEY+['Group','stock_change_pp','equity_change_pp','bond_change_pp','cash_change_pp','net_invested_amount']],on=['Group']+KEY,validate='one_to_one')
    joined['experience']=np.select([joined.previous_five_day_return_pct.gt(.000001),joined.previous_five_day_return_pct.lt(-.000001)],['gain','loss'],default='flat')
    joined.loc[joined.previous_five_day_return_pct.isna(),'experience']='unknown'
    rows=[];responses=[]
    for (grp,a,run),f in joined.groupby(['Group','Agent_ID','Run']):
        row=dict(Group=grp,Agent_ID=a,Run=run,n_days=len(f))
        f=f.assign(equity_pct=f.stock_pct+f.stock_etf_pct,filled=f.status.eq('FILLED').astype(float))
        for label,col in [('risk','risk_annual_pct'),('equity','equity_pct'),('stock','stock_pct'),('stock_etf','stock_etf_pct'),('bond','bond_etf_pct'),('cash','cash_pct'),('active','trade_induced_pp'),('frequency','filled')]:
            for stage in ['early','middle','late']:
                v=f.loc[f.period==stage,col];row[stage+'_'+label]=safe_mean(v) if len(v)==20 else np.nan
            row['delta_'+label]=row['late_'+label]-row['early_'+label]
        row.update(active_total=f.trade_induced_pp.sum(min_count=len(f)),cumulative_return_pct=f.cumulative_return_pct.iloc[-1],max_drawdown_pct=f.drawdown_pct.max(),filled=int(f.filled.sum()),zero_trade=int(f.filled.sum()==0),odd_lot=int(f.odd_fill.sum()),gain_n=int((f.experience=='gain').sum()),loss_n=int((f.experience=='loss').sum()))
        for action in ('BUY','SELL','HOLD'):row[action]=int(f.action.eq(action).sum())
        row['has_active_change']=f.trade_induced_pp.abs().gt(1e-10).any()
        rows.append(row)
        for sign,h in f.groupby('experience'):
            rr=dict(Group=grp,Agent_ID=a,Run=run,experience=sign,n=len(h),n_valid_action=h.action.notna().sum(),n_active_known=h.trade_induced_pp.notna().sum())
            for action in ('BUY','SELL','HOLD'):
                rr[action+'_count']=int(h.action.eq(action).sum());rr[action+'_prob']=rr[action+'_count']/rr['n_valid_action'] if rr['n_valid_action'] else np.nan
            for c in ('stock_change_pp','bond_change_pp','cash_change_pp','trade_induced_pp','net_invested_amount','gross_amount'):rr[c]=h[c].mean()
            rr['active_increases']=int(h.trade_induced_pp.gt(1e-10).sum())
            responses.append(rr)
    return pd.DataFrame(rows),pd.DataFrame(responses)
def combined(r,e):
    if 'NA' in (r,e):return '資料不足'
    if r=='穩定':return '相對穩定' if e=='穩定' else '行為變化、RPI 相對穩定'
    if e=='穩定':return '風險狀態改變、曝險相對穩定'
    if r!=e:return '風險狀態與行為方向不一致'
    return '共同積極化' if r=='提高' else '共同保守化'
def paired(accounts,base):
    a=accounts.query("Group=='A'");b=accounts.query("Group=='B'")
    p=b.merge(a,on=['Agent_ID','Run'],suffixes=('_B','_A')).merge(base[['Agent_ID','Age_Group','Original_Risk_Group']],on='Agent_ID')
    p=p.loc[(p.n_days_A==60)&(p.n_days_B==60)].copy()
    labels=[('All',p)]
    for c in ('Age_Group','Original_Risk_Group'):
        labels.extend((str(x),g) for x,g in p.groupby(c))
    for c in ('zero_trade','gain_n','loss_n'):
        labels.append(('B_'+c,p.loc[p[c+'_B']>0]))
    metrics=['early_risk','late_risk','delta_risk','active_total','delta_active','delta_equity','delta_bond','delta_cash','delta_frequency','filled','cumulative_return_pct','max_drawdown_pct']
    out=[]
    for label,f in labels:
        for m in metrics:
            v=(f[m+'_B']-f[m+'_A']).groupby(f.Agent_ID).agg(lambda x:x.mean() if x.notna().sum()==3 else np.nan).dropna().to_numpy()
            n=len(v);avg=v.mean() if n else np.nan
            lo=hi=pval=dz=np.nan
            if n>=2:
                rng=np.random.default_rng(20261207);lo,hi=np.quantile(rng.choice(v,(10000,n),replace=True).mean(axis=1),[.025,.975])
                sims=(rng.choice([-1,1],(10000,n))*v).mean(axis=1);pval=(1+sum(np.abs(sims)>=abs(avg)-1e-12))/10001
                if np.std(v,ddof=1)>0:dz=avg/np.std(v,ddof=1)
            out.append(dict(stratum=label,metric=m,n_agents=n,mean_paired_B_minus_A=avg,CI_low=lo,CI_high=hi,paired_dz=dz,signflip_p=pval))
    return p,pd.DataFrame(out)

