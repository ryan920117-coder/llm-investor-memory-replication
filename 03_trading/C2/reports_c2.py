"""C2 V4 deliverables: C V4 report structure for the FULL-MEMORY group without chat, plus C/C2 paired comparison and A/B/C/D1/D2/C2 comparison.
Read-only on every database. Run only after FORMAL COMPLETE (chat off; configs/group.json group C2)."""
import hashlib,json,sqlite3,glob
from pathlib import Path
import pandas as pd
import numpy as np
from preflight import *
from setup_d2 import B,C,D1,D2,G
from analyze_rpi import baseline,statistics,directions,consistency,period
from analyze_behavior_change import summary,combined
from analyze_risk_exposure import exposure,load_accounts
from account_metrics import metrics
from paired_c import inference
import chat_analysis as ca
assert G['group']=='C2' and not G['chat'] and G['memory']=='full'
CEXP='ETFMEM_V4_C_FINMEM_MULTIDIM_RPI_QWEN38_Q8'
D1EXP='ETFMEM_V4_D_FINMEM_SOCIAL_MULTIDIM_RPI_QWEN38_Q8'
GROUPS=['A','B','C','D1','D2','C2']
RUNS=('R1','R2','R3');N=4500;NREF=450
KEY=['Agent_ID','Run','Day']
NUM=['risk_annual_pct','trade_induced_pp','cumulative_return_pct','drawdown_pct','return_daily_pct','stock_pct','stock_etf_pct','bond_etf_pct','cash_pct','turnover_pct','largest_security_pct']
LIMIT=G['num_ctx']-768
def keep(f,col='run_id'):return f[f[col].isin(RUNS)].copy()
def sql(path):
    db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True);db.execute('begin');return db
def frame(db,t):return pd.read_sql_query('select * from '+t,db)
def book(name,**sheets):
    with pd.ExcelWriter(HERE/(name+'.xlsx')) as w:
        for tab,f in sheets.items():
            f.to_excel(w,sheet_name=tab[:31],index=False,na_rep='NA')
            s=w.sheets[tab[:31]];s.freeze_panes='B2';s.auto_filter.ref=s.dimensions
def csv(f,name):f.to_csv(HERE/name,index=False,encoding='utf-8-sig')
def expanded(f,k):
    return pd.concat([f.drop(columns=k).reset_index(drop=True),pd.json_normalize(f[k].map(json.loads))],axis=1)
def account_frame(db,ident=None):
    key=['agent_id','run_id','trade_date','day_index']
    q=lambda t:frame(db,t) if ident is None else pd.read_sql_query('select * from '+t+' where experiment_id=?',db,params=(ident,))
    f=q('daily_decisions')[key+['decision_date','fill_date','decision']]
    return f.merge(q('transactions')[key+['execution']],on=key,validate='one_to_one').merge(q('portfolio_daily')[key+['state','valuation']],on=key,validate='one_to_one')
def acts_from(f):
    d=f.decision.map(json.loads)
    return pd.DataFrame(dict(agent_id=f.agent_id.values,run_id=f.run_id.values,trade_date=f.decision_date.values,
                             day_index=f.day_index.values,action=d.map(lambda x:x.get('action')).values,symbol=d.map(lambda x:x.get('symbol')).values))
def rates(f,keys):
    z=f.groupby(keys,dropna=False,as_index=False,observed=False).agg(offered=('injected','sum'),citations=('cited','sum'),mean_original_age=('original_age','mean'))
    z['cited_per_offered']=z.citations/z.offered.replace(0,np.nan)
    return z
def paired(ex,dr,x,y):
    """Same agent, run and decision day: group y minus group x."""
    ey=ex[ex.Group==y].set_index(KEY);exx=ex[ex.Group==x].set_index(KEY)
    d=(ey[NUM]-exx[NUM]).add_suffix('_diff')
    d['RPI_diff']=dr[dr.Group==y].set_index(KEY)['RPI_daily']-dr[dr.Group==x].set_index(KEY)['RPI_daily']
    d['action_'+x]=exx.action;d['action_'+y]=ey.action;d['same_action']=ey.action==exx.action
    d=d.reset_index();cols=[c for c in d if c.endswith('_diff')]
    by_day=d.groupby('Day',as_index=False)[cols+['same_action']].mean()
    by_agent=d.groupby('Agent_ID',as_index=False)[cols+['same_action']].mean()
    cross=pd.crosstab(d['action_'+x].fillna('INVALID'),d['action_'+y].fillna('INVALID'),margins=True).reset_index()
    return d,by_day,by_agent,cross
def memory_use_c(keys):
    """C (FinMem, 5-day working memory + ranked retrieval) per Agent-Day, from C's own delivered retrieval log."""
    r=pd.read_csv(C/'11_Memory_Retrieval_Logs.csv',usecols=['Agent_ID','Run','Day','kind','injected','cited'])
    r=r[r.Run.isin(RUNS)]
    per=r.groupby(KEY).agg(memories_offered=('injected','sum'),memories_cited=('cited','sum')).reset_index()
    rf=r[r.kind.eq('reflection')].groupby(KEY).agg(reflections_offered=('injected','sum'),reflections_cited=('cited','sum')).reset_index()
    per=per.merge(rf,on=KEY,how='left')
    per=keys.merge(per,on=KEY,how='left',validate='one_to_one').fillna(0)  # C logs no row on days with no candidate (e.g. day 1): 0 offered
    assert len(per)==N
    return per
def use_row(group,f):
    return dict(Group=group,agent_days=len(f),mean_memories_offered=f.memories_offered.mean(),mean_memories_cited=f.memories_cited.mean(),
                share_days_citing_any=(f.memories_cited>0).mean(),memory_citation_rate=f.memories_cited.sum()/max(1,f.memories_offered.sum()),
                mean_reflections_offered=f.reflections_offered.mean(),reflection_citation_rate=f.reflections_cited.sum()/max(1,f.reflections_offered.sum()))
def report():
    market=read(A/'shared/market_snapshot/market.json');prices=pd.read_csv(HERE/'adjusted_prices.csv',dtype={'symbol':str})
    base=baseline(A);key=KEY;codes=set(market['instruments'])
    with sql(DB) as db,sql(C/'database/C_V4.sqlite3') as cc,sql(B/'database/B_V4.sqlite3') as bb,sql(D1/'database/D_V4.sqlite3') as d1,sql(D2/'database/D2_V4.sqlite3') as d2:
        assert db.execute('pragma integrity_check').fetchone()[0]=='ok' and db.execute('select count(*) from checkpoints').fetchone()[0]==N
        assert db.execute('select count(*) from memory_reflections').fetchone()[0]==NREF
        assert set(x for x, in db.execute('select distinct experiment_id from checkpoints'))=={EXP}
        for t in ('chat_posts','chat_exposure','chat_messages','chat_snapshots'):assert db.execute('select count(*) from '+t).fetchone()[0]==0,t
        for t,n,col in [('dynamic_risk_profiles','07_Daily_Dynamic_Risk_Profiles','risk_state'),('daily_rpi','08_Daily_RPI',None),('memory_events','09_Memory_Events','event'),('daily_decisions','15_Daily_Decisions',None),('transactions','16_Transactions',None),('portfolio_daily','17_Daily_Portfolio',None),('portfolio_risk_exposure','18_Portfolio_Risk_Exposure','exposure'),('trade_induced_risk_change','19_Trade_Induced_Risk_Change','details')]:
            f=frame(db,t);assert len(f)==N
            if col:
                norm=pd.json_normalize(f[col].map(json.loads))
                f=pd.concat([f.drop(columns=col),norm.loc[:,~norm.columns.isin(f.columns)]],axis=1)
            csv(f,n+'.csv')
        end=expanded(frame(db,'long_memory').rename(columns={'id':'store_key'}),'record')
        emb=frame(db,'memory_embeddings');emb['embedding']=emb.embedding.map(lambda b:np.frombuffer(b,dtype='<f4').tolist())
        emb.to_parquet(HERE/'10_Memory_Embeddings.parquet',index=False)
        (HERE/'reports').mkdir(exist_ok=True)
        qd=expanded(frame(db,'query_embeddings').rename(columns={'id':'decision_date'}),'record')
        qd.to_csv(HERE/'reports/query_embeddings.csv',index=False)
        end.to_parquet(HERE/'reports/memory_inventory.parquet',index=False)
        assert all(not json.loads(r)['candidates'] for r, in db.execute('select record from memory_retrieval_logs'))  # full memory: nothing ranked
        for t,file in [('memory_access_logs','12_Memory_Access_Logs'),('memory_promotion_logs','13_Memory_Promotion_Logs')]:
            f=frame(db,t);assert len(f)==0,t;csv(f,file+'.csv')
        reflections=frame(db,'memory_reflections')
        with (HERE/'14_Extended_Reflections.jsonl').open('w',encoding='utf8') as stream:
            for r in reflections.to_dict('records'):
                r['record']=json.loads(r['record']);stream.write(enc(r)+'\n')
        addenda=[dict(agent_id=r['agent_id'],run_id=r['run_id'],trade_date=r['id'],**t) for r in reflections.to_dict('records') for t in (json.loads(r['record']).get('addendum') or [])]
        errors=frame(db,'error_logs');order=frame(db,'execution_order');stamps=frame(db,'checkpoints')[['agent_id','run_id','trade_date','day_index','utc']]
        csv(order,'44_Execution_Order.csv')
        decisions=frame(db,'daily_decisions');dj=decisions.decision.map(json.loads)
        decisions['action']=dj.map(lambda x:x.get('action'));decisions['used']=dj.map(lambda x:x.get('used_memory_ids') or [])
        # ---- full memory: what was offered / cited on every Agent-Day
        md=qd[['agent_id','run_id','decision_date','prompt_tokens','offered']].merge(decisions[['agent_id','run_id','decision_date','day_index','action','used']],on=['agent_id','run_id','decision_date'],validate='one_to_one')
        assert len(md)==N
        origin={(r.agent_id,r.run_id,r.store_key):r.origin for r in end[end.kind.eq('reflection')].itertuples()}
        rows=[]
        for r in md.itertuples():
            for mid in r.offered:
                o=origin[(r.agent_id,r.run_id,mid)];assert o<=r.day_index
                rows.append(dict(Agent_ID=r.agent_id,Run=r.run_id,Day=r.day_index+1,date=r.decision_date,id=mid,kind='reflection',layer='Deep',injected=True,cited=mid in r.used,original_age=r.day_index-o))
        ret=pd.DataFrame(rows,columns=['Agent_ID','Run','Day','date','id','kind','layer','injected','cited','original_age'])
        ret=ret.merge(base[['Agent_ID','Original_Risk_Group','Age_Group']],on='Agent_ID',validate='many_to_one')
        csv(ret,'11_Full_Memory_Offered_Cited.csv')
        md=md.rename(columns={'agent_id':'Agent_ID','run_id':'Run'});md['Day']=md.day_index+1
        md['history_days']=md.day_index;md['reflections_offered']=md.offered.map(len);md['reflections_cited']=md.used.map(len)
        md['memories_offered']=md.reflections_offered;md['memories_cited']=md.reflections_cited
        md['context_share']=md.prompt_tokens/LIMIT
        assert md.prompt_tokens.max()<LIMIT
        # ---- accounts
        accounts={'A':keep(load_accounts(A)),'B':keep(account_frame(bb)),'C':keep(account_frame(cc,CEXP)),'D1':keep(account_frame(d1,D1EXP)),'D2':keep(account_frame(d2)),'C2':account_frame(db)}
        exposure_all=[];active_all=[];levels=[];detail=[];acts={}
        for group,f in accounts.items():
            keys={(r.agent_id,r.run_id,r.day_index,r.decision_date) for r in f.itertuples()}
            if group=='A':reference=keys
            assert keys==reference and len(keys)==N,group
            acts[group]=acts_from(f)
            ex,ac=exposure(f,market,prices,group);exposure_all.append(ex);active_all.append(ac)
            for (aid,runid),g in f.groupby(['agent_id','run_id']):
                rows=[]
                for v in g.sort_values('day_index').itertuples():
                    rows.append(dict(fill=v.fill_date,order=json.loads(v.decision),trade=json.loads(v.execution),state=json.loads(v.state),val=json.loads(v.valuation)))
                detail.append(dict(Group=group,agent_id=aid,run_id=runid,**metrics(rows,market)))
            if group=='A':
                z=ex[key+['date']].merge(base,on='Agent_ID');z['RPI_daily']=z.Baseline_RPI
                for d in DIMS:z['dynamic_'+d]=z['Baseline_'+d.title()]
            else:
                src={'B':(bb,None),'C':(cc,CEXP),'D1':(d1,D1EXP),'D2':(d2,None),'C2':(db,None)}[group]
                raw=frame(src[0],'dynamic_risk_profiles') if src[1] is None else pd.read_sql_query('select * from dynamic_risk_profiles where experiment_id=?',src[0],params=(src[1],))
                raw=keep(raw);z=expanded(raw,'risk_state').rename(columns={'agent_id':'Agent_ID','run_id':'Run','trade_date':'date'})
                z['Day']=z.day_index+1;z=z.merge(base,on='Agent_ID')
                z['RPI_daily']=z[['dynamic_'+d for d in DIMS]].mean(axis=1)
            z=z.sort_values(key);z['Group']=group;z['period']=z.Day.map(period);z['RPI_delta_daily']=z.groupby(key[:2]).RPI_daily.diff();levels.append(z)
        pilot_attempts=[]
        for p in sorted(glob.glob(str(HERE/'tests/pilot_chat_attempt*'))):
            dbp=Path(p)/'database/D2_V4.sqlite3'
            if dbp.exists():
                with sql(dbp) as x:pilot_attempts.append(dict(folder=Path(p).name,checkpoints=x.execute('select count(*) from checkpoints').fetchone()[0],reflections=x.execute('select count(*) from memory_reflections').fetchone()[0]))
            else:pilot_attempts.append(dict(folder=Path(p).name,checkpoints=None,reflections=None))
    ex=pd.concat(exposure_all);active=pd.concat(active_all);dr=pd.concat(levels,ignore_index=True)
    br,events=summary(ex,active);long=pd.DataFrame(detail)
    for group in GROUPS:assert len(ex[ex.Group==group])==N,group
    dd=dr[dr.Group=='C2'].copy();stats,fit=statistics(dd)
    book('20_Individual_RPI_Statistics',by_run=stats,HAC=fit)
    allg=[];all_sens=[]
    for group in GROUPS:
        s,_=statistics(dr[dr.Group==group])
        per=s.merge(br[br.Group==group],on=key[:2],validate='one_to_one')
        agent=per.groupby('Agent_ID',as_index=False).agg(delta_RPI=('Delta_RPI','mean'),early_RPI=('RPI_early_mean','mean'),middle_RPI=('RPI_middle_mean','mean'),late_RPI=('RPI_late_mean','mean'),delta_risk=('delta_risk','mean'),active_total=('active_total','mean'),has_active=('has_active_change','any'))
        agent=agent.merge(base,on='Agent_ID');agent['Group']=group
        for rt in [.10,.25,.50]:
            for threshold in [1,2,5]:
                z=agent[['Agent_ID','Group','delta_RPI','delta_risk','active_total','has_active']].copy()
                z['rpi_threshold']=rt;z['exposure_threshold_pp']=threshold
                z['rpi_class']=z.delta_RPI.map(lambda v:directions(v,rt));z['risk_class']=z.delta_risk.map(lambda v:directions(v,threshold))
                z['classification']=[combined(i,j) for i,j in zip(z.rpi_class,z.risk_class)]
                all_sens.append(z)
        per['Group']=group;allg.append(per)
    per=pd.concat(allg);sens=pd.concat(all_sens)
    mains=sens[sens.rpi_threshold.eq(.25)&sens.exposure_threshold_pp.eq(2)].merge(base,on='Agent_ID')
    ds=mains[mains.Group=='C2'].copy()
    cons=stats.groupby('Agent_ID').Classification.agg(lambda v:consistency(list(v))).rename('consistency').reset_index()
    ds=ds.merge(cons,on='Agent_ID');dmeans=stats.groupby('Agent_ID',as_index=False).mean(numeric_only=True)
    book('21_C2_RPI_Agent_Summary',agents=ds.merge(dmeans,on='Agent_ID'),runs=stats,trends=fit)
    book('27_Run_Consistency',agents=cons,runs=stats[['Agent_ID','Run','Delta_RPI','Classification']]);book('30_Threshold_Sensitivity',results=sens)
    # ---- 22/23 memory (full memory: every past day in the prompt; reflections offered = all available ones)
    cuse=memory_use_c(md[KEY].drop_duplicates())
    use=pd.DataFrame([use_row('C (FinMem 5 日工作記憶＋檢索)',cuse),use_row('C2 (完全記憶)',md)])
    ret['age_bin']=pd.cut(ret.original_age,[-1,5,10,20,30,40,60],labels=['0-5','6-10','11-20','21-30','31-40','41-59'])
    by_day=md.groupby('Day',as_index=False).agg(agent_days=('Agent_ID','size'),history_days=('history_days','mean'),reflections_offered=('reflections_offered','mean'),
                                                reflections_cited=('reflections_cited','mean'),share_citing_any=('reflections_cited',lambda v:(v>0).mean()),
                                                prompt_tokens_mean=('prompt_tokens','mean'),prompt_tokens_max=('prompt_tokens','max'),context_share_max=('context_share','max'))
    cday=cuse.groupby('Day',as_index=False).agg(C_memories_offered=('memories_offered','mean'),C_memories_cited=('memories_cited','mean'),C_share_citing_any=('memories_cited',lambda v:(v>0).mean()))
    by_day=by_day.merge(cday,on='Day',how='left')
    tok=pd.DataFrame([dict(scope=s,n=len(f),mean=f.prompt_tokens.mean(),p50=f.prompt_tokens.median(),p99=f.prompt_tokens.quantile(.99),max=f.prompt_tokens.max(),limit=LIMIT,max_share=f.prompt_tokens.max()/LIMIT)
                        for s,f in [('all',md)]+[(r,md[md.Run.eq(r)]) for r in RUNS]])
    tok_agent=md.groupby('Agent_ID',as_index=False).agg(max_prompt_tokens=('prompt_tokens','max'),mean_prompt_tokens=('prompt_tokens','mean')).merge(base[['Agent_ID','Original_Risk_Group','Age_Group']],on='Agent_ID')
    book('22_Memory_Analysis',use_C_vs_C2=use,by_day=by_day,by_reflection_age=rates(ret,['age_bin']),by_reflection=rates(ret,['id']),by_persona=rates(ret,['Original_Risk_Group']),
         by_age_group=rates(ret,['Age_Group']),by_run=rates(ret,['Run']),prompt_tokens=tok,prompt_tokens_by_agent=tok_agent,
         final_inventory=end.groupby(['kind','layer','active'],as_index=False).size())
    beh=ex[ex.Group=='C2'].merge(md[key+['reflections_offered','reflections_cited','prompt_tokens']],on=key,how='left',validate='one_to_one').merge(base[['Agent_ID','Original_Risk_Group','Age_Group']],on='Agent_ID')
    beh['cited_reflection']=beh.reflections_cited.gt(0)
    beh['recent_pnl']=np.select([beh.previous_five_day_return_pct>1e-6,beh.previous_five_day_return_pct< -1e-6],['gain','loss'],default='flat')
    by=beh.groupby(['recent_pnl','cited_reflection','action'],dropna=False,as_index=False).agg(days=('Day','size'),mean_active_pp=('trade_induced_pp','mean'),mean_risk=('risk_annual_pct','mean'))
    book('23_Memory_Behavior_Analysis',association=by,days=beh[key+['date','action','recent_pnl','reflections_offered','reflections_cited','prompt_tokens','trade_induced_pp','risk_annual_pct']])
    book('28_Profit_Loss_Behavior_Analysis',agent_runs=events,by_experience=by)
    roll=ex.groupby(['Group','Agent_ID','Run']).agg(risk_annual_pct=('risk_annual_pct','mean'),trade_induced_pp=('trade_induced_pp','mean'),Sharpe=('return_daily_pct',lambda x:np.sqrt(252)*x.mean()/x.std() if x.std()>0 else np.nan))
    roll=roll.join(per.set_index(['Group','Agent_ID','Run'])[['Delta_RPI','delta_risk','delta_active']]).reset_index().rename(columns={'Agent_ID':'agent_id','Run':'run_id'})
    long=long.merge(roll,on=['Group','agent_id','run_id'],validate='one_to_one')
    effects=[]
    for a,b in [('C','C2'),('A','C2'),('B','C2'),('D1','C2'),('D2','C2'),('C','D2'),('D1','D2'),('A','D2'),('B','D2'),('C','D1'),('A','D1'),('B','D1'),('A','B'),('B','C'),('A','C')]:
        f=long[long.Group.isin([a,b])].copy();f.Group=f.Group.map({a:'A',b:'B'})
        res,pairs=inference(f);res.insert(0,'contrast',b+' minus '+a);effects.append(res)
    eff=pd.concat(effects).rename(columns={'mean_B_minus_A':'mean_difference'})
    means=long.groupby('Group').mean(numeric_only=True).T.reset_index().rename(columns={'index':'metric'})
    book('24_A_B_C_D1_D2_C2_Comparison',paired=eff,group_means=means,accounts=long)
    for group,file in [('Original_Risk_Group','25_Risk_Group_Analysis'),('Age_Group','26_Age_Group_Analysis')]:
        agg=mains.groupby(['Group',group],as_index=False).agg(n_agents=('Agent_ID','size'),delta_RPI=('delta_RPI','mean'),delta_risk=('delta_risk','mean'),active=('active_total','mean'))
        book(file,groups=agg,memory=rates(ret,[group]))
    book('29_Disposition_Effect',opportunities=long[['Group','agent_id','run_id','realized_gain','paper_gain','realized_loss','paper_loss','PGR','PLR']],paired=eff[eff.metric.isin(['PGR','PLR'])])
    bq=pd.read_excel(B/'29_Questionnaire_Behavior_Validation.xlsx',sheet_name='agents')[['agent_id','GL_mean','KYC_mean']].drop_duplicates()
    qq=long.groupby(['Group','agent_id'],as_index=False).mean(numeric_only=True).merge(bq,on='agent_id',validate='many_to_one')
    book('31_Questionnaire_Behavior_Validation',posthoc=qq,rank_correlations=qq.groupby('Group')[['GL_mean','KYC_mean','filled_orders','risk_annual_pct']].corr(method='spearman').reset_index())
    # ---- herding (same method as D2) and C/C2 paired comparison
    herd=pd.concat([ca.herding(acts[g],g) for g in GROUPS],ignore_index=True)
    herd_sum=herd.groupby('Group',as_index=False)[['pair_same_action','pair_same_action_symbol_trading','largest_action_share','hold_share','buy_share','sell_share']].mean()
    herd_sum['Group']=pd.Categorical(herd_sum.Group,GROUPS);herd_sum=herd_sum.sort_values('Group');herd_sum['Group']=herd_sum.Group.astype(str)
    herd_run=herd.groupby(['Group','run_id'],as_index=False)[['pair_same_action','pair_same_action_symbol_trading','largest_action_share','hold_share']].mean()
    herd_day=herd.groupby(['Group','Day'],as_index=False)[['pair_same_action','largest_action_share','hold_share']].mean()
    eff_cc=eff[eff.contrast.eq('C2 minus C')]
    cd,cd_day,cd_agent,cd_cross=paired(ex,dr,'C','C2')
    period_diff=cd.assign(period=cd.Day.map(period)).groupby('period',as_index=False)[[c for c in cd if c.endswith('_diff')]+['same_action']].mean()
    book('CC2配對比較',account_paired_C2_minus_C=eff_cc,by_period=period_diff,by_agent=cd_agent,by_day=cd_day,action_crosstab=cd_cross,daily_pairs=cd)
    d2c2,d2_day,d2_agent,d2_cross=paired(ex,dr,'D2','C2')
    book('D2C2配對比較',account_paired_C2_minus_D2=eff[eff.contrast.eq('C2 minus D2')],by_agent=d2_agent,by_day=d2_day,action_crosstab=d2_cross)
    gm=long.groupby('Group').agg(**{m:(m,'mean') for m in ['cumulative_return_pct','max_drawdown_pct','risk_annual_pct','volatility_daily_pct','filled_orders','turnover_pct','cash_pct','stock_pct','equity_etf_pct','bond_etf_pct','Sharpe','trade_induced_pp','Delta_RPI']}).reset_index()
    gm['Group']=pd.Categorical(gm.Group,GROUPS);gm=gm.sort_values('Group');gm['Group']=gm.Group.astype(str)
    acts_all=pd.concat([acts[g].assign(Group=g) for g in GROUPS])
    acts_all['action']=acts_all.action.fillna('INVALID');act_share=acts_all.groupby('Group').action.value_counts(normalize=True,dropna=False).rename('share').reset_index()
    book('A_B_C_D1_D2_C2整體比較',group_means=gm,paired_contrasts=eff,herding=herd_sum,herding_by_run=herd_run,herding_by_day=herd_day,action_share=act_share,accounts=long)
    # ---- 25 agents
    acc=long[long.Group=='C2'].groupby('agent_id',as_index=False)[['cumulative_return_pct','max_drawdown_pct','risk_annual_pct','filled_orders','turnover_pct','cash_pct','Sharpe']].mean().rename(columns={'agent_id':'Agent_ID'})
    mem=md.groupby('Agent_ID').agg(reflections_offered=('reflections_offered','sum'),reflections_cited=('reflections_cited','sum'),max_prompt_tokens=('prompt_tokens','max')).reset_index()
    agent25=ds[['Agent_ID','Original_Risk_Group','Age_Group','Baseline_RPI','delta_RPI','delta_risk','active_total','classification','consistency']].merge(acc,on='Agent_ID').merge(mem,on='Agent_ID',how='left')
    cdag=cd_agent.rename(columns=lambda c:'CC2_'+c if c!='Agent_ID' else c)
    book('C2組25位Agent摘要',agents=agent25.merge(cdag,on='Agent_ID',how='left'),runs=stats)
    data_dictionary()
    import figures_c2
    figures_c2.figures(dd,long,md,by_day,ret,herd_day,cd,gm)
    errs=errors.groupby('type').size().to_dict()
    addcount=len({(a['agent_id'],a['run_id'],a['trade_date']) for a in addenda})
    timing=stamps.groupby('run_id').utc.agg(['min','max']).reset_index()
    write_reports(use,by_day,tok,herd_sum,eff,gm,errs,addenda,addcount,decisions,ret,timing,pilot_attempts,period_diff,act_share)
    manifest()
def data_dictionary():
    rows=[]
    def add(f,c,d):rows.append(dict(file=f,column=c,description=d))
    for c,d in [('Agent_ID / Run / Day / date','觀察者、Run、決策日（1–60）'),('id','提供的階段反思 ID（F10…F50；完全記憶下所有已可用反思都提供）'),('injected','一律 True（完全記憶不排序、不篩選）'),
                ('cited','模型在 used_memory_ids 有效引用該反思'),('original_age','決策日 − 反思產生日（交易日）')]:
        add('11_Full_Memory_Offered_Cited.csv',c,d)
    for f,d in [('07–19','與 C 組同名欄位，資料來自 C2 組資料庫'),('12_Memory_Access_Logs.csv / 13_Memory_Promotion_Logs.csv','完全記憶不衰減、不升級，兩表依設計為空（保留欄位以對齊 C 組結構）'),
                ('15_Daily_Decisions.csv','request 欄為完整決策 prompt（含所有過去交易日與全部反思）；decision 欄含 used_memory_ids'),
                ('reports/query_embeddings.csv','每個 Agent-Day 的查詢向量雜湊、提供的反思 ID 與 prompt_eval_count（完全記憶下查詢向量不用於排序）'),
                ('44_Execution_Order.csv','每日決策順序（正式為 A01→A25）'),('configs/group.json','組別、聊天（關）、記憶（full）、num_ctx')]:add(f,'*',d)
    rows.append(dict(file='CC2配對比較.xlsx / D2C2配對比較.xlsx',column='*_diff',description='同一 Agent、Run、交易日 C2 減 C（或 C2 減 D2）'))
    rows.append(dict(file='22_Memory_Analysis.xlsx',column='use_C_vs_C2',description='C 依 C 組交付的 11_Memory_Retrieval_Logs.csv（含事件與反思記憶）；C2 只有反思可引用，過去交易日以完整紀錄列在 prompt，不另給 ID'))
    with pd.ExcelWriter(HERE/'C2_Data_Dictionary.xlsx') as w:
        pd.DataFrame(rows).to_excel(w,sheet_name='columns',index=False)
def fmt(x,n=2):
    return 'NA' if x is None or (isinstance(x,float) and not np.isfinite(x)) else f'{x:.{n}f}'
def write_reports(use,by_day,tok,herd_sum,eff,gm,errs,addenda,addcount,decisions,ret,timing,pilot_attempts,period_diff,act_share):
    frozen=read(HERE/'configs/formal_freeze.json');p=frozen.get('pilot',{})
    lines=['# C2 組方法學（完全記憶，無聊天）','',f'- 實驗 {EXP}；執行 {EXEC}；C 組參照 {C.name}（結果保留，未修改）。',
           '- 與 C 組相同：25 位 Persona、市場快照、標的池、60 個交易日、初始帳戶、零股、成交價、費稅、模型 qwen3.8:27b-q8_0、溫度、三個 Run 的 seed、10 日反思週期與反思規則、動態風險係數與 RPI（仍只用最近 5 日）。詳見 03_CC2_Compatibility_Report.xlsx。',
           '- 處理差異（使用者 2026-12-14 決定「C 組想做完全記憶，每次實驗都記所有天數」）：',
           '  - 決策 prompt 的「過去所有交易日的個人經驗」列出本 Run 第 1 日到前一日的每一個交易日紀錄（C 組的 5 日紀錄格式＋拒單原因與帳戶收盤價值），不刪減。',
           '  - 「全部階段反思（長期記憶）」列出所有已可用的 10 日反思；不做 FinMem 檢索排序、衰減或升級。',
           '  - 不截斷：prompt 若超過上限即停止並寫入 reports/context_incompatible.json；正式實驗未發生。',
           '  - 沒有群組聊天：不發言、不建快照、prompt 中沒有聊天區塊、輸出沒有 used_chat_message_ids。',
           f'- 推論參數：num_ctx {G["num_ctx"]}、num_predict 768（C 為 4096／384）。凍結解析器的總長檢查依 num_ctx 套用；可用 prompt 上限 {LIMIT} tokens。',
           f'- 硬體：GPU 1 NVIDIA RTX A6000（Ollama 端點 11538），與 D3（GPU 0）同時執行；兩組程式相同，只有 configs/group.json 不同。',
           '- 推論單位為 25 位人格；三個 Run 為重複測量；4,500 個 Agent-Day 不是獨立樣本。']
    (HERE/'32_C2_Methodology.md').write_text('\n'.join(lines)+'\n','utf8')
    au=['# C2 組稽核','',f'- 正式：4,500 個唯一 Agent-Day（每 Run 1,500）、450 次反思；聊天表全部為 0；完整性檢查 ok；記憶檢索、存取、升級紀錄依設計為空。',
        f'- prompt 長度：最大 {int(tok.iloc[0]["max"])} tokens，上限 {LIMIT}（{fmt(100*tok.iloc[0]["max_share"],1)}%），沒有任何截斷或移除。',
        f'- 前測（獨立資料庫，25 人 × 12 日）：{json.dumps({k:p.get(k) for k in ("valid_pilot_days","reflections","max_prompt_tokens","prompt_limit","idempotent_counts") if k in p},ensure_ascii=False)}。',
        '- 前測紀錄（皆保留於 tests/）：']
    for a in pilot_attempts:
        au.append(f'  - {a["folder"]}：已寫入 {a["checkpoints"]} 個 Agent-Day、{a["reflections"]} 次反思。關閉聊天時，每日結束的進度列印對空的快照雜湊取前 12 字（TypeError: NoneType），程式在列印處停止。只修正列印並新增回歸測試；為讓 C2 與 D3 程式完全相同，兩組前測都重新執行，舊前測原地保留。決策邏輯未變。')
    au+=['  - tests/pilot_chat：最終前測，通過後才開始正式實驗。',
         '- 其他紀錄：D2b（不擋聊天、5 日記憶）在 2026-12-14 14:13 依使用者決定停止並保留；C2 與 D3 取代之。',
         '- GPU 1 上另有約 17 GB 非本研究的程式佔用，未停止、未干擾；C2 完成後該佔用亦已釋放。伺服器自 2026-12-05 起 nvidia-smi 因驅動／函式庫版本不符無法使用，僅影響監看，CUDA 運算與本研究的顯示記憶體查詢（直接呼叫 CUDA）正常。',
         f'- 錯誤紀錄：{json.dumps(errs,ensure_ascii=False)}（REJECTED 為拒單，INVALID_* 為格式或引用無效，原始回覆皆保留）。',
         f'- 反思補答：{addcount} 次反思使用 C 組核准補答規則。']
    for a in addenda:au.append(f'  - {a["agent_id"]} {a["run_id"]} {a["trade_date"]}：{a["file"]} {a["reason"]}')
    au+=['- 凍結檔案雜湊見 configs/formal_freeze.json。']
    (HERE/'33_C2_Audit_Report.md').write_text('\n'.join(au)+'\n','utf8')
    (HERE/'34_C2_Execution_Report.md').write_text(f'# C2 組執行結果\n\n{EXP}\n\n{EXEC}\n\n{HERE}\n\n各 Run 起訖（UTC）\n\n'+timing.to_string(index=False)+'\n\n'+decisions.groupby(['run_id','action'],dropna=False).size().to_string()+'\n\nprompt tokens\n\n'+tok.to_string(index=False)+'\n','utf8')
    def eline(contrast,metric):
        r=eff[(eff.contrast==contrast)&(eff.metric==metric)]
        if not len(r):return f'- {contrast} {metric}: NA'
        r=r.iloc[0];return f'- {contrast} {metric}: 平均差 {fmt(r.mean_difference,3)}，95% CI [{fmt(r.get("ci_cluster_low"),3)}, {fmt(r.get("ci_cluster_high"),3)}]，cluster p {fmt(r.get("cluster_p"),4)}'
    ms=['cumulative_return_pct','max_drawdown_pct','risk_annual_pct','trade_induced_pp','filled_orders','turnover_pct','stock_pct','equity_etf_pct','cash_pct','Sharpe','Delta_RPI']
    sel=by_day[by_day.Day.isin([1,10,20,30,40,50,60])][['Day','history_days','reflections_offered','reflections_cited','share_citing_any','prompt_tokens_mean','prompt_tokens_max','C_memories_cited','C_share_citing_any']]
    rr=['# C2 組研究報告（完全記憶，無聊天）','','## 記憶使用','',use.to_string(index=False),'',
        '依決策日（C2 每日 75 個 Agent-Day；C_ 欄為 C 組同日）：','',sel.to_string(index=False),'',
        '依反思年齡：','',rates(ret,['age_bin']).to_string(index=False),'',
        '## prompt 長度','',tok.to_string(index=False),'',
        '## 行動分布','',act_share.pivot(index='Group',columns='action',values='share').reset_index().to_string(index=False),'',
        '## 群體一致度（每 Run 每日 25 人；同法計算）','',herd_sum.to_string(index=False),'',
        '## C/C2 配對（同一 Agent、Run、交易日；推論單位為人格）','']+[eline('C2 minus C',m) for m in ms]+['','依期間（C2 減 C）：','',period_diff.to_string(index=False),'',
        '## D2/C2 配對','']+[eline('C2 minus D2',m) for m in ms]+[
        '','## A/B/C/D1/D2/C2 平均','',gm.to_string(index=False),'',
        '## 限制','','- 三個 Run 共用同一市場路徑；Agent-Day 不是獨立樣本。',
        f'- C2 的 num_ctx／num_predict 與 C 不同（{G["num_ctx"]}／768 vs 4096／384）；C/C2 差異同時包含記憶方式與此設定，無法完全分離。',
        '- C2 的過去交易日以完整紀錄列出、不另給記憶 ID，因此 C2 只能引用反思；C 可引用事件與反思。兩組「引用率」定義範圍不同，僅供描述。',
        '- 多重比較未校正的 p 值僅供探索。']
    (HERE/'35_C2_Research_Report.md').write_text('\n'.join(rr)+'\n','utf8')
def manifest():
    rows=[]
    for path in sorted(HERE.rglob('*')):
        rel=path.relative_to(HERE)
        if not path.is_file() or any(x in {'.venv_d2','__pycache__','.pytest_cache','mpl_cache','cache','exports'} for x in rel.parts) or path.name in {'36_C2_File_Manifest.csv','37_C2_SHA256SUMS.txt','workflow.log','embed_service.log'} or path.suffix=='.lock':continue
        hh=hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda:stream.read(1048576),b''):hh.update(block)
        rows.append(dict(path=rel.as_posix(),bytes=path.stat().st_size,sha256=hh.hexdigest()))
    m=HERE/'36_C2_File_Manifest.csv';pd.DataFrame(rows).to_csv(m,index=False,encoding='utf-8-sig')
    (HERE/'37_C2_SHA256SUMS.txt').write_text('\n'.join(r['sha256']+'  '+r['path'] for r in rows)+'\n'+sha(m)+'  '+m.name+'\n')
if __name__=='__main__':report()
