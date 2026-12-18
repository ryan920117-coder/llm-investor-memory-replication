"""C2 V4 charts (PNG + SVG). English axis text."""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from preflight import HERE
plt.rcParams['font.family']=['DejaVu Sans','Noto Sans CJK JP'];plt.rcParams['svg.fonttype']='none'
GROUPS=['A','B','C','D1','D2','C2']
COL={'A':'#8c8c8c','B':'#4C72B0','C':'#55A868','D1':'#C44E52','D2':'#8172B3','C2':'#DD8452'}
def figures(dd,long,md,by_day,ret,herd_day,cd,gm,limit=None):
    folder=HERE/'charts';folder.mkdir(exist_ok=True)
    def save(n,title,fig,units,count):
        fig.suptitle(title);fig.text(.015,.008,f'C2 V4 full memory | {units} | n={count}',fontsize=8)
        fig.tight_layout(rect=(0,.04,1,.96))
        for ext in ('svg','png'):fig.savefig(folder/(f'C2_{n:02d}_'+title.replace('/','_').replace(' ','_')+'.'+ext),dpi=150)
        plt.close(fig)
    def chart(n,title,fun,nobs,units,size=(10,5)):
        f,ax=plt.subplots(figsize=size);fun(ax);save(n,title,f,units,nobs)
    f,axs=plt.subplots(5,5,figsize=(19,13),sharex=True,sharey=True)
    for ax,(aid,h) in zip(axs.flat,dd.groupby('Agent_ID')):
        for rr,g in h.groupby('Run'):ax.plot(g.Day,g.RPI_daily,color=['#2875a4','#ab5027','#368658'][int(rr[-1])-1],label=rr)
        ax.set_title(aid);ax.set_ylim(.9,5.1)
    axs.flat[0].legend(fontsize=6);save(1,'C2 RPI trajectories',f,'Score 1-5 by decision day',len(dd))
    def tokens(ax):
        ax.plot(by_day.Day,by_day.prompt_tokens_mean,label='mean');ax.plot(by_day.Day,by_day.prompt_tokens_max,label='max')
        lim=int(round(by_day.prompt_tokens_max.max()/by_day.context_share_max.max()))
        ax.axhline(lim,color='r',ls='--',label=f'{lim} limit');ax.set_ylabel('prompt_eval_count');ax.set_xlabel('decision day');ax.legend()
    chart(2,'Decision prompt tokens by day',tokens,len(md),'All 4,500 C2 agent-days; full history grows daily')
    def cites(ax):
        ax.plot(by_day.Day,100*by_day.share_citing_any,label='C2: agent-days citing >=1 reflection',color=COL['C2'])
        ax.plot(by_day.Day,100*by_day.C_share_citing_any,label='C: agent-days citing >=1 memory',color=COL['C'])
        ax.set_ylabel('%');ax.set_xlabel('decision day');ax.legend()
    chart(3,'Memory citation by day C vs C2',cites,len(md),'Descriptive; C2 can cite reflections only, C events and reflections')
    def age(ax):
        g=ret.groupby('age_bin',observed=False).cited.mean()*100;g.plot.bar(ax=ax,color=COL['C2']);ax.set_ylabel('% of offered reflections cited');ax.set_xlabel('reflection age (trading days)');ax.tick_params(axis='x',rotation=0)
    chart(4,'Reflection citation by age',age,len(ret),'All offered reflections, 3 runs pooled')
    def herd(ax):
        for g in GROUPS:
            h=herd_day[herd_day.Group==g];ax.plot(h.Day,100*h.pair_same_action,label=g,color=COL[g])
        ax.set_ylabel('% of agent pairs with same action');ax.legend()
    chart(5,'Herding same action share by day',herd,len(herd_day),'Mean over 3 runs; 300 pairs per run-day')
    def perf(ax):
        long.groupby('Group')[['cumulative_return_pct','max_drawdown_pct']].mean().reindex(GROUPS).plot.bar(ax=ax);ax.set_ylabel('%');ax.tick_params(axis='x',rotation=0);ax.legend(loc='upper left',bbox_to_anchor=(1.01,1),fontsize=8)
    chart(6,'A-B-C-D1-D2-C2 account performance',perf,len(long),'Mean of 75 accounts per group')
    def risk(ax):
        long.groupby('Group')[['risk_annual_pct','cash_pct','equity_etf_pct','stock_pct']].mean().reindex(GROUPS).plot.bar(ax=ax);ax.set_ylabel('%');ax.tick_params(axis='x',rotation=0);ax.legend(loc='upper left',bbox_to_anchor=(1.01,1),fontsize=8)
    chart(7,'A-B-C-D1-D2-C2 risk and allocation',risk,len(long),'Mean of 75 accounts per group')
    def cdday(ax):
        cd.groupby('Day')[['cumulative_return_pct_diff','risk_annual_pct_diff','cash_pct_diff']].mean().plot(ax=ax);ax.axhline(0,color='k',lw=.6);ax.set_ylabel('pp, C2 minus C')
    chart(8,'C-C2 paired daily differences',cdday,len(cd),'Same agent, run and day; mean over 75 pairs')
    chart(9,'C-C2 same action share by day',lambda ax:(cd.groupby('Day').same_action.mean().mul(100).plot(ax=ax),ax.set_ylabel('% agent-runs with same action')),len(cd),'C2 vs C, same agent/run/day')
    def rpi(ax):
        ax.plot(dd.groupby('Day').RPI_daily.mean(),color=COL['C2'],label='C2');ax.set_ylabel('mean RPI');ax.set_xlabel('decision day');ax.legend()
    chart(10,'C2 mean RPI by day',rpi,len(dd),'Mean over 25 agents x 3 runs')
