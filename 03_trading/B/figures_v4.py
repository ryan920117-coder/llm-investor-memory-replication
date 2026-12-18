from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from analyze_rpi import DIMS

def other_figures(out,stage,base,daily,report,accounts,events,cons,sensitivity,archive):
    def save(fig,name,source,n):
        fig.suptitle(name.replace('_',' '));fig.text(.02,.01,f'{stage} | {source} | n={n}',fontsize=8)
        fig.tight_layout(rect=(0,.04,1,.95));fig.savefig(out/(name+'.svg'));fig.savefig(out/(name+'.png'),dpi=130);plt.close(fig)
    def lineplot(frame,x,y,group,name):
        fig,ax=plt.subplots(figsize=(10,5))
        for label,g in frame.groupby(group):
            h=g.groupby(x)[y].mean();ax.plot(h.index,h.values,label=str(label))
        ax.set_xlabel(x);ax.set_ylabel(y+' (1–5)');ax.legend();save(fig,name,'Observed V4 controls',len(frame))
    if not daily.empty:
        f=daily.merge(base[['Agent_ID','Age_Group','Original_Risk_Group']],on='Agent_ID')
        for number,ys in [('02',[('RPI_daily','RPI')]),('03',[('dynamic_'+d,d) for d in DIMS])]:
            fig,grid=plt.subplots(5,5,figsize=(20,14),sharex=True,sharey=True)
            for aid,ax in zip(base.Agent_ID,grid.flat):
                g=f[f.Agent_ID==aid];ax.set_title(aid)
                for rr,h in g.groupby('Run'):
                    for j,(col,label) in enumerate(ys):
                        ax.plot(h.Day,h[col],linestyle={'R1':'-','R2':'--','R3':':'}[rr],color=['#2465a5','#ba6200','#008862'][j],label=rr+': '+label)
                ax.set_ylim(.9,5.1)
            grid.flat[0].legend(fontsize=6);fig.supxlabel('Decision day');fig.supylabel('Score (1–5)');save(fig,number+'_Agent_trajectories','Observed V4 controls',len(f))
        lineplot(f,'Day','RPI_daily','Original_Risk_Group','04_PR_group_RPI');lineplot(f,'Day','RPI_daily','Age_Group','05_Age_group_RPI')
        fig,ax=plt.subplots();f.groupby('period').RPI_daily.mean().reindex(['early','middle','late']).plot.bar(ax=ax);ax.set_ylabel('Mean RPI (1–5)');save(fig,'06_RPI_period_means','Observed V4 states',len(f))
        v=report.dropna(subset=['Mean_RPI_Range'])
        if len(v):
            fig,ax=plt.subplots(figsize=(10,4));ax.bar(v.Agent_ID,v.Mean_RPI_Range);ax.tick_params(axis='x',rotation=90);ax.set_ylabel('Mean within-run range (RPI points)');save(fig,'07_RPI_range','Complete V4 runs',len(v))
        v=report.dropna(subset=['Mean_Delta_RPI','Portfolio_Risk_Change'])
        if len(v):
            fig,ax=plt.subplots();ax.scatter(v.Mean_Delta_RPI,v.Portfolio_Risk_Change);ax.axhline(0);ax.axvline(0);ax.set_xlabel('Late minus early RPI');ax.set_ylabel('Annualized risk change (pp)');save(fig,'08_RPI_and_risk_change','V4 paired measures',len(v))
        cs=cons[(cons.threshold==.25)&(cons.Run_Consistency!='資料不足')]
        if len(cs):
            mapping={'一致積極化':'increasing','一致保守化':'decreasing','相對穩定':'stable','部分一致':'partial','不穩定或方向不一致':'inconsistent','混合變化':'mixed'}
            fig,ax=plt.subplots();cs.Run_Consistency.map(mapping).value_counts().plot.bar(ax=ax,rot=25);ax.set_ylabel('Agents');save(fig,'09_Run_classifications','Three complete V4 runs',len(cs))
            fig,ax=plt.subplots(figsize=(5,8));hm=cs[['R1','R2','R3']].apply(lambda x:x.map({'提高':1,'降低':-1,'穩定':0}));im=ax.imshow(hm,aspect='auto',vmin=-1,vmax=1,cmap='coolwarm');ax.set_yticks(range(len(cs)),cs.Agent_ID);ax.set_xticks([0,1,2],['R1','R2','R3']);fig.colorbar(im,ticks=[-1,0,1]);save(fig,'12_Run_direction_consistency','Run direction (-1, 0, +1)',len(cs))
            fig,ax=plt.subplots();t=cons[cons.Run_Consistency!='資料不足'].copy();t['class']=t.Run_Consistency.map(mapping);pd.crosstab(t.threshold,t['class']).plot.bar(ax=ax);ax.set_ylabel('Agents');save(fig,'13_RPI_threshold_sensitivity','Complete V4 runs',len(cs))
    both=accounts.pivot_table(index=['Agent_ID','Run'],columns='Group',values='delta_risk')
    if {'A','B'}<=set(both):
        paired=both.dropna().groupby('Agent_ID').mean()
        if len(paired):
            fig,ax=plt.subplots(figsize=(10,5));paired.plot.bar(ax=ax);ax.set_ylabel('Late minus early annualized risk (pp)');save(fig,'10_A_B_exposure_change','Paired account paths',len(paired))
    q=archive/'shared/questionnaires/Validation_V3'
    final=json.loads((q/'09_Final_Passed_Agents.json').read_bytes())
    scores={}
    for agent in final['agents']:
        aid=agent['agent_id'];values=[]
        for key in agent['gl_test_ids']:
            result=json.loads((q/'Raw_Responses/GL'/aid/(key+'.json')).read_bytes())
            assert result['status']=='VALID' and result['persona_hash']==agent['persona_sha256']
            values.append(result['total'])
        assert len(values)==3;scores[aid]=np.mean(values)
    fig,ax=plt.subplots()
    for group,g in accounts.groupby('Group'):
        m=g.groupby('Agent_ID').filled.mean();ax.scatter(m.index.map(scores),m,label=group,alpha=.65)
    ax.legend();ax.set_xlabel('Mean validated G&L total (13–47)');ax.set_ylabel('Mean filled orders per run');save(fig,'14_GL_and_trading','Frozen G&L totals; observed accounts',accounts.Agent_ID.nunique())

