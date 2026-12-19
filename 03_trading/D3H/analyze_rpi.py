"""RPI measurement and trend analyses, using only persisted daily dimensions."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.stats.stattools import durbin_watson

ROOT=Path(__file__).resolve().parent
PROTOCOL=json.loads((ROOT/'analysis_protocol.json').read_text('utf8'))
TARGET=PROTOCOL['target_experiment']
DIMS=PROTOCOL['dimensions']
ZH=['報酬追求程度','短期波動容忍度','損失容忍度']
KEY=['Agent_ID','Run','Day']
RUNS=['R1','R2','R3']
def baseline(archive):
    roster=json.loads((archive/'shared/personas/agents.json').read_bytes())
    out=[]
    for p in roster:
        bg,r=p['agent_input']['人物與財務背景'],p['agent_input']['風險特質控制值（1 至 5 分）']
        vals=[r[k] for k in ZH]
        if len(r)!=8 or any(type(x)!=int or not 1<=x<=5 for x in vals):raise ValueError(p['agent_id'])
        out.append(dict(Agent_ID=p['agent_id'],Age=bg['年齡'],Age_Group=bg['年齡區間'],Original_Risk_Group='PR'+p['控制碼'][1:],Persona_Version=p['survey_reference']['version'],**dict(zip(['Baseline_Return_Seeking','Baseline_Volatility_Tolerance','Baseline_Loss_Tolerance'],vals)),Baseline_RPI=sum(vals)/3))
    frame=pd.DataFrame(out).sort_values('Agent_ID')
    if list(frame.Agent_ID)!=[f'A{i:02}' for i in range(1,26)]:raise ValueError('Invalid roster')
    return frame
def directions(delta,threshold):
    if pd.isna(delta):return 'NA'
    if delta>=threshold-1e-12:return '提高'
    if delta<=-threshold+1e-12:return '降低'
    return '穩定'
def consistency(dirs):
    if len(dirs)!=3 or 'NA' in dirs:return '資料不足'
    if len(set(dirs))==1:return {'提高':'一致積極化','降低':'一致保守化','穩定':'相對穩定'}[dirs[0]]
    if '提高' in dirs and '降低' in dirs:return '不穩定或方向不一致'
    if dirs.count('穩定')==1:return '部分一致'
    return '混合變化'
def period(day):
    if not 1<=day<=60:raise ValueError('Invalid formal day')
    return ['early','middle','late'][(int(day)-1)//20]
def daily(frame,base):
    f=frame.copy()
    required=KEY+['date','experiment_id']+['dynamic_'+d for d in DIMS]
    if not set(required)<=set(f):raise ValueError('Missing persisted daily fields: '+str(set(required)-set(f)))
    if not f.experiment_id.eq(TARGET).all() or f.duplicated(KEY).any() or not f.Run.isin(RUNS).all():raise ValueError('Mixed or duplicate trials')
    if not f.Agent_ID.isin(base.Agent_ID).all():raise ValueError('Unknown agent')
    f=f.sort_values(KEY).merge(base[['Agent_ID','Baseline_RPI']],on='Agent_ID',validate='many_to_one')
    cols=['dynamic_'+d for d in DIMS]
    x=f[cols].apply(pd.to_numeric,errors='raise')
    if ((x<1)|(x>5)).any().any():raise ValueError('RPI dimension outside 1–5')
    f[cols]=x;f['RPI_daily']=x.mean(axis=1,skipna=False)
    f['RPI_delta_baseline']=f.RPI_daily-f.Baseline_RPI
    first=f.Day.eq(1)&f.RPI_daily.notna()
    if not np.allclose(f.loc[first,'RPI_delta_baseline'],0,atol=1e-10):raise ValueError('Day 1 differs from Excel')
    for d in DIMS:
        initial=base.set_index('Agent_ID')['Baseline_'+d.title()]
        if not np.allclose(f.loc[first,'dynamic_'+d],f.loc[first,'Agent_ID'].map(initial)):raise ValueError('Day 1 control mismatch')
    g=f.groupby(['Agent_ID','Run'])
    f['RPI_delta_daily']=g.RPI_daily.diff().where(g.Day.diff().eq(1))
    f['period']=f.Day.map(period)
    return f
def statistics(frame):
    rows=[];fits=[]
    for (a,run),g in frame.groupby(KEY[:2]):
        y=g.RPI_daily.dropna();d=g.RPI_delta_daily.dropna();b=g.Baseline_RPI.iloc[0]
        periods=g.groupby('period').RPI_daily.agg(['mean','count'])
        means={p:periods.loc[p,'mean'] if p in periods.index and periods.loc[p,'count']==20 else np.nan for p in ('early','middle','late')}
        full=len(y)==60 and set(g.Day)==set(range(1,61))
        delta=means['late']-means['early'] if full else np.nan
        row=dict(Agent_ID=a,Run=run,n_valid=len(y),complete=full,Baseline_RPI=b,Last_RPI=g.loc[g.Day.eq(60),'RPI_daily'].get(g.loc[g.Day.eq(60)].index[0],np.nan) if g.Day.eq(60).any() else np.nan,
            Mean_RPI=y.mean(),Minimum_RPI=y.min(),Maximum_RPI=y.max(),SD_RPI=y.std(),RPI_Range=y.max()-y.min(),Max_Rise=max(0,y.max()-b) if len(y) else np.nan,Max_Fall=max(0,b-y.min()) if len(y) else np.nan,
            Max_Daily_Rise=max(0,d.max()) if len(d) else np.nan,Max_Daily_Fall=max(0,-d.min()) if len(d) else np.nan,Mean_Abs_Daily=d.abs().mean(),
            Days_Above=int((y>b+1e-10).sum()),Days_Below=int((y<b-1e-10).sum()),Days_Equal=int(np.isclose(y,b,atol=1e-10,rtol=0).sum()),
            **{f'RPI_{k}_mean':v for k,v in means.items()},Delta_RPI=delta,Delta_RPI_baseline=means['late']-b,Classification=directions(delta,.25))
        for dim in DIMS:
            z=g['dynamic_'+dim].dropna();row[dim+'_range']=z.max()-z.min();row[dim+'_boundary']=bool(z.isin([1,5]).any()) if len(z) else None
        fit=dict(Agent_ID=a,Run=run,n_valid=len(y),slope=np.nan,SE_HAC=np.nan,CI_low=np.nan,CI_high=np.nan,R_squared=np.nan,trend_59=np.nan,DW=np.nan,residual_lag1=np.nan,nonmonotonic=None)
        if full:
            if np.ptp(y.to_numpy())<1e-12:fit.update(slope=0.,SE_HAC=0.,CI_low=0.,CI_high=0.,trend_59=0.,nonmonotonic=False)
            else:
                model=sm.OLS(y.to_numpy(),sm.add_constant(g.Day.to_numpy())).fit(cov_type='HAC',cov_kwds={'maxlags':4,'use_correction':True},use_t=True)
                resid=model.resid;ci=model.conf_int()[1];slope=model.params[1]
                fit.update(slope=slope,SE_HAC=model.bse[1],CI_low=ci[0],CI_high=ci[1],R_squared=model.rsquared,trend_59=59*slope,
                    DW=durbin_watson(resid) if np.linalg.norm(resid)>1e-10 else np.nan,residual_lag1=pd.Series(resid).autocorr() if np.std(resid)>1e-10 else np.nan,nonmonotonic=delta*slope< -1e-12)
        rows.append(row);fits.append(fit)
    return pd.DataFrame(rows),pd.DataFrame(fits)

