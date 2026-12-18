import pandas as pd
import numpy as np
from scipy import stats
import statsmodels.formula.api as smf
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
