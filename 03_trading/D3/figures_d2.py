"""D2 V4 charts (PNG + SVG). English axis text; CJK fallback font for any Chinese labels."""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from preflight import HERE
plt.rcParams['font.family']=['DejaVu Sans','Noto Sans CJK JP'];plt.rcParams['svg.fonttype']='none'
GROUPS=['A','B','C','D1','D2']
COL={'A':'#8c8c8c','B':'#4C72B0','C':'#55A868','D1':'#C44E52','D2':'#8172B3'}
def figures(dd,ds,long,expo,dayf,posts,infl,al,align,herd_day,cd,r_day,gm):
    folder=HERE/'charts';folder.mkdir(exist_ok=True)
    def save(n,title,fig,units,count):
        fig.suptitle(title);fig.text(.015,.008,f'D2 V4 | {units} | n={count}',fontsize=8)
        fig.tight_layout(rect=(0,.04,1,.96))
        for ext in ('svg','png'):fig.savefig(folder/(f'D2_{n:02d}_'+title.replace('/','_').replace(' ','_')+'.'+ext),dpi=150)
        plt.close(fig)
    def chart(n,title,fun,nobs,units,size=(10,5)):
        f,ax=plt.subplots(figsize=size);fun(ax);save(n,title,f,units,nobs)
    f,axs=plt.subplots(5,5,figsize=(19,13),sharex=True,sharey=True)
    for ax,(aid,h) in zip(axs.flat,dd.groupby('Agent_ID')):
        for rr,g in h.groupby('Run'):ax.plot(g.Day,g.RPI_daily,color=['#2875a4','#ab5027','#368658'][int(rr[-1])-1],label=rr)
        ax.set_title(aid);ax.set_ylim(.9,5.1)
    axs.flat[0].legend(fontsize=6);save(1,'D2 RPI trajectories',f,'Score 1-5 by decision day',len(dd))
    chart(2,'Chat citation rate by day',lambda ax:(ax.plot(r_day.Day,100*r_day.message_citation_rate,label='per offered message'),ax.plot(r_day.Day,100*r_day.agent_day_citation_share,label='agent-days citing >=1 message'),ax.set_ylabel('%'),ax.legend()),int(expo.citable.sum()),'Day 1-60, 3 runs pooled')
    def byrisk(ax):
        g=expo[expo.citable].groupby('Original_Risk_Group').cited.mean()*100;g.plot.bar(ax=ax,color=COL['D2']);ax.set_ylabel('% of offered messages cited');ax.tick_params(axis='x',rotation=0)
    chart(3,'Chat citation by observer risk group',byrisk,int(expo.citable.sum()),'Message-level rate; personas are the inference unit')
    def authors(ax):
        g=infl.set_index('author_id').sort_index();ax.bar(g.index,g.times_cited,color=COL['D2']);ax.set_ylabel('times cited by others');ax.tick_params(axis='x',rotation=90)
    chart(4,'Citations received by author',authors,int(infl.times_cited.sum()),'3 runs pooled')
    def status(ax):
        s=posts.groupby(['Day','status']).size().unstack(fill_value=0);s=s.div(s.sum(axis=1),axis=0)*100
        for c in [x for x in ('valid','filtered','invalid') if x in s]:ax.plot(s.index,s[c],label=c)
        ax.set_ylabel('% of posts');ax.legend()
    chart(5,'Post status by day',status,len(posts),'25 posts x 3 runs per day')
    def herd(ax):
        for g in GROUPS:
            h=herd_day[herd_day.Group==g];ax.plot(h.Day,100*h.pair_same_action,label=g,color=COL[g])
        ax.set_ylabel('% of agent pairs with same action');ax.legend()
    chart(6,'Herding same action share by day',herd,len(herd_day),'Mean over 3 runs; 300 pairs per run-day')
    def align_bar(ax):
        v=align.set_index('Group')[['same_action_all','same_action_author_trade','same_action_and_symbol_author_trade']]*100
        v.index=[{'D2 觀察者 vs 其引用訊息的作者':'D2 cited authors','D2 觀察者 vs 看到但未引用的作者':'D2 seen, not cited','D2 全部成員配對（同 Run 同日）':'D2 all pairs',
                  'D1 全部成員配對':'D1 all pairs','C 全部成員配對（無社交資訊）':'C all pairs (no social)'}.get(i,i) for i in v.index]
        v.columns=['same action (all)','same action | author traded','same action+symbol | author traded']
        v.plot.bar(ax=ax);ax.set_ylabel('%');ax.tick_params(axis='x',rotation=15);ax.legend(loc='upper left',bbox_to_anchor=(1.01,1),fontsize=8)
    chart(7,'Alignment with same-day author actions',align_bar,len(al),'Descriptive; common market data also produces similarity',(11,5))
    def perf(ax):
        long.groupby('Group')[['cumulative_return_pct','max_drawdown_pct']].mean().reindex(GROUPS).plot.bar(ax=ax);ax.set_ylabel('%');ax.tick_params(axis='x',rotation=0);ax.legend(loc='upper left',bbox_to_anchor=(1.01,1),fontsize=8)
    chart(8,'A-B-C-D1-D2 account performance',perf,len(long),'Mean of 75 accounts per group')
    def risk(ax):
        long.groupby('Group')[['risk_annual_pct','cash_pct','equity_etf_pct','stock_pct']].mean().reindex(GROUPS).plot.bar(ax=ax);ax.set_ylabel('%');ax.tick_params(axis='x',rotation=0);ax.legend(loc='upper left',bbox_to_anchor=(1.01,1),fontsize=8)
    chart(9,'A-B-C-D1-D2 risk and allocation',risk,len(long),'Mean of 75 accounts per group')
    def cdday(ax):
        cd.groupby('Day')[['cumulative_return_pct_diff','risk_annual_pct_diff','cash_pct_diff']].mean().plot(ax=ax);ax.axhline(0,color='k',lw=.6);ax.set_ylabel('pp, D2 minus C')
    chart(10,'C-D2 paired daily differences',cdday,len(cd),'Same agent, run and day; mean over 75 pairs')
    chart(11,'C-D2 same action share by day',lambda ax:(cd.groupby('Day').same_action.mean().mul(100).plot(ax=ax),ax.set_ylabel('% agent-runs with same action')),len(cd),'D2 vs C, same agent/run/day')
    def tokens(ax):
        ax.hist(dayf.prompt_tokens,bins=40,alpha=.7,label='decision');ax.hist(posts.prompt_tokens.dropna(),bins=40,alpha=.7,label='post')
        ax.axvline(7424,color='r',ls='--',label='7424 limit');ax.legend();ax.set_xlabel('prompt_eval_count')
    chart(12,'Prompt tokens with group chat',tokens,len(dayf)+len(posts),'All D2 agent-days')
    def heat(ax):
        v=expo[expo.citable].pivot_table(index='observer_id',columns='author_id',values='cited',aggfunc='mean')*100
        im=ax.imshow(v,aspect='auto',vmin=0,vmax=max(1,np.nanmax(v.values)));ax.set_xticks(range(len(v.columns)),v.columns,rotation=90,fontsize=6);ax.set_yticks(range(len(v)),v.index,fontsize=6)
        ax.set_xlabel('author');ax.set_ylabel('observer');ax.figure.colorbar(im,label='% cited')
    chart(13,'Chat citation heatmap observer by author',heat,int(expo.citable.sum()),'Observer x author',(9,8))
