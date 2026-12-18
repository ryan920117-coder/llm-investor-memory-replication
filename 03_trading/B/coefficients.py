import hashlib,json,math,sqlite3
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import t
from preflight import *

def estimate():
    db=sqlite3.connect(DB)
    f=pd.read_sql_query('select * from risk_calibration_multidimensional where experiment_id=? and execution_id=? order by agent_id,scenario_id,repeat_id',db,params=(EXP,EXEC))
    assert len(f)==375 and f.raw_path.nunique()==375
    values=pd.json_normalize(f.scores.map(json.loads))
    raw=pd.concat([f.drop(columns='scores'),values],axis=1)
    for path in raw.raw_path:
        assert (HERE/path).is_file()
    raw['packet_sha256']=[sha(HERE/p) for p in raw.raw_path]
    raw.to_excel(HERE/'04_Risk_Calibration_Raw_Results.xlsx',index=False)
    raw.to_csv(HERE/'calibration/raw.csv',index=False)
    profiles=pd.DataFrame(read(HERE/'personas/baseline.json')).set_index('agent_id')
    agg=raw.groupby(['agent_id','scenario_return'])[list(DIMS)].agg(['mean','std'])
    results={};residuals=[];individual=[];neutral=[];group=[];asym=[]
    for k,zh in DIMS.items():
        means=agg[k]['mean'].unstack()
        difference=means.sub(means[0],axis=0).drop(columns=0)
        x=np.array(difference.columns,dtype=float); agent_slopes=difference.to_numpy()@x/(x@x)
        X=np.tile(x,len(means));Y=difference.to_numpy().flatten()
        res=sm.OLS(Y,X[:,None]).fit(cov_type='cluster',cov_kwds={'groups':np.repeat(means.index,len(x))})
        b=float(res.params[0]);se=float(res.bse[0]);margin=float(t.ppf(.975,24)*se)
        rng=np.random.default_rng(481712);bs=rng.choice(agent_slopes,(10000,25),replace=True).mean(axis=1)
        assert len(Y)==100 and np.isfinite([b,se,*bs]).all() and np.isclose(np.mean(agent_slopes),b)
        results[k]={'beta':b,'cluster_se':se,'ci95_cluster_t':[b-margin,b+margin],'ci95_agent_bootstrap':np.quantile(bs,[.025,.975]).tolist(),'n_agent':25,'n_centered_nonzero':100,'at_floor':int((raw[k]==1).sum()),'at_ceiling':int((raw[k]==5).sum()),'mean_repeat_sd':float(agg[k]['std'].mean())}
        for aid,slope in zip(means.index,agent_slopes):
            pr=profiles.loc[aid,'PR'];individual.append(dict(agent_id=aid,PR=pr,dimension=k,beta=slope))
            neutral.append(dict(agent_id=aid,dimension=k,excel=profiles.loc[aid,zh],neutral=means.loc[aid,0],difference=means.loc[aid,0]-profiles.loc[aid,zh]))
            for scenario in x:
                y=difference.loc[aid,scenario]
                residuals.append(dict(agent_id=aid,dimension=k,scenario_return=scenario,delta=y,fitted=b*scenario,residual=y-b*scenario))
    ind=pd.DataFrame(individual);resid=pd.DataFrame(residuals)
    with pd.ExcelWriter(HERE/'05_Risk_Coefficient_Estimation.xlsx') as w:
        pd.DataFrame(results).T.to_excel(w,'共同係數');resid.to_excel(w,'殘差',index=False)
        ind.to_excel(w,'個別探索',index=False);ind.groupby(['PR','dimension']).beta.mean().to_excel(w,'PR探索')
        agg.to_excel(w,'情境平均與重測標準差');resid.groupby(['dimension','scenario_return']).agg({'residual':['mean','std'],'delta':'mean'}).to_excel(w,'非線性與不對稱')
        raw[list(DIMS)].corr().to_excel(w,'維度相關');pd.DataFrame(neutral).to_excel(w,'中性評分與基線',index=False)
    obj=dict(experiment_id=EXP,execution_id=EXEC,coefficient_version='V4-three-dimensional-OLS-1',formula='clip(baseline + beta * clip(five_day_return_pp,-5,5),1,5)',calibration_sha256=sha(HERE/'calibration/raw.csv'),precision=0.1,model_digest=read(A/'shared/configs/01_Experiment_Config.json')['digest'],results=results)
    frozen=HERE/'risk_coefficients_b_v4.json'
    if frozen.exists():assert read(frozen)==obj
    else:write(frozen,obj)
    write(HERE/'06_Risk_Coefficients_V4.json',obj)
    with db:
        db.execute('create table if not exists risk_coefficients(experiment_id text,execution_id text,dimension text,beta real,provenance text,primary key(experiment_id,execution_id,dimension))')
        for k in DIMS:db.execute('insert or ignore into risk_coefficients values(?,?,?,?,?)',(EXP,EXEC,k,results[k]['beta'],enc(obj)))
    db.close()
    print('375 calibrations frozen',results,flush=True)

