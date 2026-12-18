"""D3 V4 charts (PNG + SVG). English axis text."""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from preflight import HERE
plt.rcParams['font.family']=['DejaVu Sans','Noto Sans CJK JP'];plt.rcParams['svg.fonttype']='none'
GROUPS=['A','B','C','D1','D2','C2','D3']
COL={'A':'#8c8c8c','B':'#4C72B0','C':'#55A868','D1':'#C44E52','D2':'#8172B3','C2':'#DD8452','D3':'#937860'}
def figures(dd,long,md,by_day,ret,herd_day,c2d3,gm,expo,dayf,posts,infl,al,align,r_day,d2r_day,rep,limit):
    folder=HERE/'charts';folder.mkdir(exist_ok=True)
    def save(n,title,fig,units,count):
        fig.suptitle(title);fig.text(.015,.008,f'D3 V4 full memory + no-filter chat | {units} | n={count}',fontsize=8)
        fig.tight_layout(rect=(0,.04,1,.96))
        for ext in ('svg','png'):fig.savefig(folder/(f'D3_{n:02d}_'+title.replace('/','_').replace(' ','_')+'.'+ext),dpi=150)
        plt.close(fig)
    def chart(n,title,fun,nobs,units,size=(10,5)):
        f,ax=plt.subplots(figsize=size);fun(ax);save(n,title,f,units,nobs)
    f,axs=plt.subplots(5,5,figsize=(19,13),sharex=True,sharey=True)
    for ax,(aid,h) in zip(axs.flat,dd.groupby('Agent_ID')):
        for rr,g in h.groupby('Run'):ax.plot(g.Day,g.RPI_daily,color=['#2875a4','#ab5027','#368658'][int(rr[-1])-1],label=rr)
        ax.set_title(aid);ax.set_ylim(.9,5.1)
    axs.flat[0].legend(fontsize=6);save(1,'D3 RPI trajectories',f,'Score 1-5 by decision day',len(dd))
    def tokens(ax):
        ax.plot(by_day.Day,by_day.prompt_tokens_mean,label='D3 mean',color=COL['D3']);ax.plot(by_day.Day,by_day.prompt_tokens_max,label='D3 max',color=COL['D3'],ls=':')
        ax.plot(by_day.Day,by_day.C2_prompt_tokens_mean,label='C2 mean',color=COL['C2']);ax.plot(by_day.Day,by_day.C2_prompt_tokens_max,label='C2 max',color=COL['C2'],ls=':')
        ax.axhline(limit,color='r',ls='--',label=f'{limit} D3 limit');ax.axhline(32000,color='r',ls=':',lw=.8,label='32000 C2 limit')
        ax.set_ylabel('prompt_eval_count');ax.set_xlabel('decision day');ax.legend(fontsize=8)
    chart(2,'Decision prompt tokens by day D3 vs C2',tokens,len(md),'All 4,500 agent-days per group; full history grows daily')
    def chatday(ax):
        ax.plot(r_day.Day,100*r_day.agent_day_citation_share,label='D3: agent-days citing >=1 message',color=COL['D3'])
        ax.plot(d2r_day.Day,100*d2r_day.agent_day_citation_share,label='D2: agent-days citing >=1 message',color=COL['D2'])
        ax.plot(r_day.Day,100*r_day.message_citation_rate,label='D3: per offered message',color=COL['D3'],ls=':')
        ax.plot(d2r_day.Day,100*d2r_day.message_citation_rate,label='D2: per offered message',color=COL['D2'],ls=':')
        ax.set_ylabel('%');ax.set_xlabel('decision day');ax.legend(fontsize=8)
    chart(3,'Chat citation by day D2 vs D3',chatday,int(expo.citable.sum()),'3 runs pooled; D2 filtered posts, D3 none')
    def age(ax):
        g=ret.groupby('age_bin',observed=False).cited.mean()*100;g.plot.bar(ax=ax,color=COL['D3']);ax.set_ylabel('% of offered reflections cited');ax.set_xlabel('reflection age (trading days)');ax.tick_params(axis='x',rotation=0)
    chart(4,'Reflection citation by age',age,len(ret),'All offered reflections, 3 runs pooled')
    def authors(ax):
        g=infl.set_index('author_id').sort_index();ax.bar(g.index,g.times_cited,color=COL['D3']);ax.set_ylabel('times cited by others');ax.tick_params(axis='x',rotation=90)
    chart(5,'Citations received by author',authors,int(infl.times_cited.sum()),'3 runs pooled')
    def herd(ax):
        for g in GROUPS:
            h=herd_day[herd_day.Group==g];ax.plot(h.Day,100*h.pair_same_action,label=g,color=COL[g])
        ax.set_ylabel('% of agent pairs with same action');ax.legend(fontsize=8)
    chart(6,'Herding same action share by day',herd,len(herd_day),'Mean over 3 runs; 300 pairs per run-day')
    def align_bar(ax):
        v=align.set_index('Group')[['same_action_all','same_action_author_trade','same_action_and_symbol_author_trade']]*100
        v.index=[{'D3 觀察者 vs 其引用訊息的作者':'D3 cited authors','D3 觀察者 vs 看到但未引用的作者':'D3 seen, not cited','D3 全部成員配對（同 Run 同日）':'D3 all pairs',
                  'C2 全部成員配對（完全記憶、無社交資訊）':'C2 all pairs (no social)','D2 全部成員配對':'D2 all pairs','C 全部成員配對（無社交資訊）':'C all pairs (no social)'}.get(i,i) for i in v.index]
        v.columns=['same action (all)','same action | author traded','same action+symbol | author traded']
        v.plot.bar(ax=ax);ax.set_ylabel('%');ax.tick_params(axis='x',rotation=15);ax.legend(loc='upper left',bbox_to_anchor=(1.01,1),fontsize=8)
    chart(7,'Alignment with same-day author actions',align_bar,len(al),'Descriptive; common market data also produces similarity',(11,5))
    def perf(ax):
        long.groupby('Group')[['cumulative_return_pct','max_drawdown_pct']].mean().reindex(GROUPS).plot.bar(ax=ax);ax.set_ylabel('%');ax.tick_params(axis='x',rotation=0);ax.legend(loc='upper left',bbox_to_anchor=(1.01,1),fontsize=8)
    chart(8,'A-B-C-D1-D2-C2-D3 account performance',perf,len(long),'Mean of 75 accounts per group')
    def risk(ax):
        long.groupby('Group')[['risk_annual_pct','cash_pct','equity_etf_pct','stock_pct']].mean().reindex(GROUPS).plot.bar(ax=ax);ax.set_ylabel('%');ax.tick_params(axis='x',rotation=0);ax.legend(loc='upper left',bbox_to_anchor=(1.01,1),fontsize=8)
    chart(9,'A-B-C-D1-D2-C2-D3 risk and allocation',risk,len(long),'Mean of 75 accounts per group')
    def cdday(ax):
        c2d3.groupby('Day')[['cumulative_return_pct_diff','risk_annual_pct_diff','cash_pct_diff']].mean().plot(ax=ax);ax.axhline(0,color='k',lw=.6);ax.set_ylabel('pp, D3 minus C2')
    chart(10,'C2-D3 paired daily differences',cdday,len(c2d3),'Same agent, run and day; mean over 75 pairs')
    chart(11,'C2-D3 same action share by day',lambda ax:(c2d3.groupby('Day').same_action.mean().mul(100).plot(ax=ax,color=COL['D3']),ax.set_ylabel('% agent-runs with same action')),len(c2d3),'D3 vs C2, same agent/run/day')
    def reprate(ax):
        v=rep.set_index('Group').reindex(GROUPS)[['identical_pct','sim_ge_08_pct']];v.columns=['identical to previous day','similarity >= 0.8']
        v.plot.bar(ax=ax,color=['#1F2A44','#A9B4C4']);ax.set_ylabel('% of agent-days (days 2-60)');ax.tick_params(axis='x',rotation=0);ax.set_ylim(0,100)
    chart(12,'Reason repetition by group',reprate,int(rep.agent_days.sum()),'Own reason vs own previous-day reason; 4,425 agent-days per group')
    def heat(ax):
        v=expo[expo.citable].pivot_table(index='observer_id',columns='author_id',values='cited',aggfunc='mean')*100
        im=ax.imshow(v,aspect='auto',vmin=0,vmax=max(1,np.nanmax(v.values)));ax.set_xticks(range(len(v.columns)),v.columns,rotation=90,fontsize=6);ax.set_yticks(range(len(v)),v.index,fontsize=6)
        ax.set_xlabel('author');ax.set_ylabel('observer');ax.figure.colorbar(im,label='% cited')
    chart(13,'Chat citation heatmap observer by author',heat,int(expo.citable.sum()),'Observer x author',(9,8))
    def ptok(ax):
        ax.hist(dayf.prompt_tokens,bins=40,alpha=.7,label='decision');ax.hist(posts.prompt_tokens.dropna(),bins=40,alpha=.7,label='post')
        ax.axvline(limit,color='r',ls='--',label=f'{limit} limit');ax.legend();ax.set_xlabel('prompt_eval_count')
    chart(14,'Prompt tokens with full memory and group chat',ptok,len(dayf)+len(posts),'All D3 agent-days')
