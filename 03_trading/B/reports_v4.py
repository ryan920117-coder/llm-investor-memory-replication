import json,sqlite3,shutil,hashlib
from pathlib import Path
from types import SimpleNamespace
import pandas as pd
import numpy as np
from scipy import stats
import statsmodels.formula.api as smf
from preflight import *
from account_metrics import metrics
from generate_rpi_reports import run,sql_inputs,book
from analyze_risk_exposure import load_accounts
from compatibility import run as compatibility
from analyze_rpi import directions
def hsh(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''):h.update(block)
    return h.hexdigest()
def paired_accounts(archive,b,market):
    rows=[]
    for group,frame in [('A',load_accounts(archive)),('B',b)]:
        for (agent,runid),series in frame.groupby(['agent_id','run_id']):
            series=series.sort_values('day_index');assert len(series)==60
            values=[]
            for row in series.itertuples():
                assert market['days'][row.day_index]==row.decision_date
                vals={k:(json.loads(v) if isinstance(v,str) else v) for k,v in {'order':row.decision,'trade':row.execution,'state':row.state,'val':row.valuation}.items()}
                values.append({**vals,'fill':row.fill_date})
            rows.append(dict(Group=group,agent_id=agent,run_id=runid,gross_amount=sum(float(v['trade']['gross']) for v in values),**metrics(values,market)))
    return pd.DataFrame(rows)
def inference(long):
    idx=['agent_id','run_id'];a=long[long.Group.eq('A')].set_index(idx).drop(columns='Group')
    b=long[long.Group.eq('B')].set_index(idx).drop(columns='Group');assert set(a.index)==set(b.index)
    d=b-a; rng=np.random.default_rng(20261207);rows=[]
    for k in d:
        x=d[k].groupby(level=0).apply(lambda v:v.mean() if v.notna().all() and len(v)==3 else np.nan).dropna()
        v=x.to_numpy(float);n=len(v);r=dict(metric=k,n_agent=n,n_agent_runs=int(d[k].notna().sum()),mean_B_minus_A=x.mean())
        if n>1:
            ci=np.quantile(rng.choice(v,(10000,n),replace=True).mean(1),[.025,.975]);sd=x.std()
            r.update(ci_cluster_low=ci[0],ci_cluster_high=ci[1],paired_dz=v.mean()/sd if sd else np.nan,paired_t_p=stats.ttest_1samp(v,0).pvalue if sd else np.nan,wilcoxon_p=stats.wilcoxon(v).pvalue if np.any(v) else 1.)
            f=d[[k]].dropna().reset_index().rename(columns={k:'diff'})
            if len(f.agent_id.unique())>=2 and f['diff'].std()>1e-12:
                m=smf.ols('diff ~ C(run_id, Sum)',data=f).fit(cov_type='cluster',cov_kwds={'groups':f.agent_id},use_t=True)
                r.update(run_adjusted_difference=m.params['Intercept'],cluster_se=m.bse['Intercept'],cluster_p=m.pvalues['Intercept'])
        rows.append(r)
    return pd.DataFrame(rows),d.reset_index()
def main():
    from trading_v4 import DAILY
    with sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True) as db:
        db.execute('begin')
        assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
        assert dict(db.execute('select run_id,count(*) from checkpoints group by run_id'))=={'R1':1500,'R2':1500,'R3':1500}
        assert all(db.execute('select count(*) from '+t).fetchone()[0]==4500 for t in DAILY)
        names=[('dynamic_risk_profiles','07_Daily_Dynamic_Risk_Profiles'),('daily_rpi','08_Daily_RPI'),('memory_events','09_Memory_Events'),('memory_window_daily','10_Memory_Window_Daily'),('daily_decisions','11_Daily_Decisions'),('transactions','12_Transactions'),('portfolio_daily','13_Daily_Portfolio'),('portfolio_risk_exposure','14_Portfolio_Risk_Exposure'),('trade_induced_risk_change','15_Trade_Induced_Risk_Change')]
        for table,name in names:
            df=pd.read_sql_query('select * from '+table+' order by run_id,agent_id,day_index',db)
            if table=='dynamic_risk_profiles':df=pd.concat([df.drop(columns='risk_state'),pd.json_normalize(df.risk_state.map(json.loads))],axis=1)
            df.to_csv(HERE/(name+'.csv'),index=False,encoding='utf-8-sig')
    out=HERE/'reports/detail';run(SimpleNamespace(archive=A,output=out,db=DB,daily_csv=None))
    mapping={'03_Individual_RPI_Statistics':'17_Individual_RPI_Statistics','04_RPI_Time_Series_Regression':'18_RPI_Time_Series_Regression','05_Run_Consistency':'19_Run_Consistency','08_Risk_Propensity_Behavior_Classification':'20_Risk_Propensity_Behavior_Classification','09_B_RPI_Agent_Summary':'21_B_RPI_Agent_Summary','13_Risk_Group_Analysis':'23_Risk_Group_Analysis','14_Age_Group_Analysis':'24_Age_Group_Analysis','11_Profit_Loss_Behavior_Analysis':'25_Profit_Loss_Behavior_Analysis','12_RPI_Threshold_Sensitivity':'27_RPI_Threshold_Sensitivity'}
    for src,dst in mapping.items():shutil.copyfile(out/(src+'.xlsx'),HERE/(dst+'.xlsx'))
    sens=pd.read_excel(HERE/'27_RPI_Threshold_Sensitivity.xlsx')
    book(HERE,'28_Risk_Exposure_Threshold_Sensitivity.xlsx',Threshold_1_2_5=sens[sens.RPI_threshold.eq(.25)])
    raw,b=sql_inputs(DB);market=read(A/'shared/market_snapshot/market.json')
    long=paired_accounts(A,b,market)
    rx=pd.read_csv(out/'06_Portfolio_Risk_Exposure.csv').groupby(['Group','Agent_ID','Run'],as_index=False)[['risk_annual_pct','trade_induced_pp']].mean().rename(columns={'Agent_ID':'agent_id','Run':'run_id'})
    long=long.merge(rx,on=['Group','agent_id','run_id'],validate='one_to_one')
    effects,pairs=inference(long)
    book(HERE,'22_A_vs_B_Comparison.xlsx',paired_tests=effects,paired_runs=pairs,accounts=long)
    book(HERE,'26_Disposition_Effect.xlsx',opportunities=long[['Group','agent_id','run_id','realized_gain','paper_gain','realized_loss','paper_loss','PGR','PLR']],paired=effects[effects.metric.isin(['PGR','PLR'])])
    qpath=A/'shared/questionnaires/Validation_V3'
    q=read(qpath/'09_Final_Passed_Agents.json')
    questions=[]
    for p in q['agents']:
        a=p['agent_id'];tot={}
        for name in ('GL','KYC'):
            totals=[read(qpath/'Raw_Responses'/name/a/(s+'.json'))['total'] for s in p[name.lower()+'_test_ids']]
            assert len(totals)==3;tot[name+'_mean']=np.mean(totals)
        questions.append(dict(agent_id=a,**tot))
    qf=long.groupby(['Group','agent_id'],as_index=False).mean(numeric_only=True).merge(pd.DataFrame(questions),on='agent_id',validate='many_to_one')
    qc=[]
    for group,g in qf.groupby('Group'):
        for k in ('risk_annual_pct','trade_induced_pp','filled_orders','asset_hhi','stock_pct'):
            for reference in ('GL_mean','KYC_mean'):
                v=g[[reference,k]].dropna();rho,p=stats.spearmanr(v[reference],v[k]) if v.nunique().min()>1 else (np.nan,np.nan)
                qc.append(dict(group=group,metric=k,questionnaire=reference,n=len(v),spearman=rho,p=p))
    book(HERE,'29_Questionnaire_Behavior_Validation.xlsx',post_hoc=pd.DataFrame(qc),agents=qf)
    profiles=pd.read_csv(HERE/'07_Daily_Dynamic_Risk_Profiles.csv');dims=[]
    for (aid,r),g in profiles.groupby(['agent_id','run_id']):
        for d in DIMS:
            y=g['dynamic_'+d];dims.append(dict(agent_id=aid,run_id=r,dimension=d,minimum=y.min(),maximum=y.max(),range=y.max()-y.min(),early=y.iloc[:20].mean(),middle=y.iloc[20:40].mean(),late=y.iloc[40:].mean(),abs_day_change=y.diff().abs().mean()))
    book(HERE,'16_Individual_Risk_Profile_Changes.xlsx',dimension_run=pd.DataFrame(dims))
    compatibility();shutil.copyfile(HERE/'methodology.md',HERE/'30_B_Methodology.md')
    from finish_reports import finish
    finish(out,long,qf,pd.DataFrame(dims),effects)
if __name__=='__main__':main()

