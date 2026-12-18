"""D2 V4 deliverables (C V4 report structure + D2 group-chat tables + C/D2, D1/D2 and A/B/C/D1/D2 comparisons). Read-only on all databases."""
import hashlib,json,sqlite3,os
import pandas as pd
import numpy as np
from preflight import *
from setup_d2 import B,C,D1
from analyze_rpi import baseline,statistics,directions,consistency,period
from analyze_behavior_change import summary,combined
from analyze_risk_exposure import exposure,load_accounts
from account_metrics import metrics
from paired_c import inference
import chat,chat_analysis as ca
CEXP='ETFMEM_V4_C_FINMEM_MULTIDIM_RPI_QWEN38_Q8'
D1EXP='ETFMEM_V4_D_FINMEM_SOCIAL_MULTIDIM_RPI_QWEN38_Q8'
GROUPS=['A','B','C','D1','D2']
RUNS=('R1','R2','R3');N=4500;NREF=450
KEY=['Agent_ID','Run','Day']
NUM=['risk_annual_pct','trade_induced_pp','cumulative_return_pct','drawdown_pct','return_daily_pct','stock_pct','stock_etf_pct','bond_etf_pct','cash_pct','turnover_pct','largest_security_pct']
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
    z=f.groupby(keys,dropna=False,as_index=False).agg(candidate_days=('id','size'),eligible=('eligible','sum'),retrieved=('selected','sum'),provided=('injected','sum'),citations=('cited','sum'),mean_original_age=('original_age','mean'))
    z['retrieved_per_eligible']=z.retrieved/z.eligible.replace(0,np.nan)
    z['cited_per_provided']=z.citations/z.provided.replace(0,np.nan)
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
def report():
    market=read(A/'shared/market_snapshot/market.json');prices=pd.read_csv(HERE/'adjusted_prices.csv',dtype={'symbol':str})
    base=baseline(A);key=KEY;days=market['days'];codes=set(market['instruments'])
    with sql(DB) as db,sql(C/'database/C_V4.sqlite3') as cc,sql(B/'database/B_V4.sqlite3') as bb,sql(D1/'database/D_V4.sqlite3') as d1:
        assert db.execute('pragma integrity_check').fetchone()[0]=='ok' and db.execute('select count(*) from checkpoints').fetchone()[0]==N
        assert db.execute('select count(*) from memory_reflections').fetchone()[0]==NREF
        assert set(x for x, in db.execute('select distinct experiment_id from checkpoints'))=={EXP}
        for t,n in [('chat_posts',N),('chat_exposure',N),('chat_messages',N),('chat_snapshots',180)]:assert db.execute('select count(*) from '+t).fetchone()[0]==n,t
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
        expanded(frame(db,'query_embeddings').rename(columns={'id':'decision_date'}),'record').to_csv(HERE/'reports/query_embeddings.csv',index=False)
        end.to_parquet(HERE/'reports/memory_inventory.parquet',index=False)
        retrieval=[]
        for r in frame(db,'memory_retrieval_logs').itertuples():
            for mem in json.loads(r.record)['candidates']:
                retrieval.append(dict(Agent_ID=r.agent_id,Run=r.run_id,Day=mem['day']+1,date=r.id,**mem))
        ret=pd.DataFrame(retrieval);ret['older_than_five']=ret.original_age.gt(5)
        ret=ret.merge(base[['Agent_ID','Original_Risk_Group','Age_Group']],on='Agent_ID',validate='many_to_one')
        csv(ret,'11_Memory_Retrieval_Logs.csv')
        for t,file in [('memory_access_logs','12_Memory_Access_Logs'),('memory_promotion_logs','13_Memory_Promotion_Logs')]:csv(frame(db,t),file+'.csv')
        reflections=frame(db,'memory_reflections')
        with (HERE/'14_Extended_Reflections.jsonl').open('w',encoding='utf8') as stream:
            for r in reflections.to_dict('records'):
                r['record']=json.loads(r['record']);stream.write(enc(r)+'\n')
        addenda=[dict(agent_id=r['agent_id'],run_id=r['run_id'],trade_date=r['id'],**t) for r in reflections.to_dict('records') for t in (json.loads(r['record']).get('addendum') or [])]
        # ---- chat raw tables
        posts=ca.posts_frame(db,EXP);expo=ca.exposure_frame(db,EXP);dayf=ca.day_frame(db,EXP)
        snaps=frame(db,'chat_snapshots').drop(columns='snapshot');msgs=frame(db,'chat_messages');errors=frame(db,'error_logs');order=frame(db,'execution_order')
        assert len(expo)==N*24 and len(posts)==N and len(dayf)==N
        csv(expo,'38_Chat_Message_Exposure.csv');csv(dayf,'39_Chat_Agent_Day_Log.csv');csv(posts,'40_Chat_Posts.csv')
        csv(snaps,'41_Chat_Snapshots.csv');csv(msgs,'42_Chat_Messages.csv');csv(order,'44_Execution_Order.csv')
        with (HERE/'43_Chat_Exposure.jsonl').open('w',encoding='utf8') as stream:
            for a,rn,d,rec in db.execute('select agent_id,run_id,id,record from chat_exposure order by run_id,id,agent_id'):stream.write(enc(dict(agent_id=a,run_id=rn,trade_date=d,record=json.loads(rec)))+'\n')
        expo.to_parquet(HERE/'reports/chat_message_exposure.parquet',index=False)
        # ---- accounts
        accounts={'A':keep(load_accounts(A)),'B':keep(account_frame(bb)),'C':keep(account_frame(cc,CEXP)),'D1':keep(account_frame(d1,D1EXP)),'D2':account_frame(db)}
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
                src={'B':(bb,None),'C':(cc,CEXP),'D1':(d1,D1EXP),'D2':(db,None)}[group]
                raw=frame(src[0],'dynamic_risk_profiles') if src[1] is None else pd.read_sql_query('select * from dynamic_risk_profiles where experiment_id=?',src[0],params=(src[1],))
                raw=keep(raw);z=expanded(raw,'risk_state').rename(columns={'agent_id':'Agent_ID','run_id':'Run','trade_date':'date'})
                z['Day']=z.day_index+1;z=z.merge(base,on='Agent_ID')
                z['RPI_daily']=z[['dynamic_'+d for d in DIMS]].mean(axis=1)
            z=z.sort_values(key);z['Group']=group;z['period']=z.Day.map(period);z['RPI_delta_daily']=z.groupby(key[:2]).RPI_daily.diff();levels.append(z)
        decisions=frame(db,'daily_decisions');decisions['action']=decisions.decision.map(lambda s:json.loads(s).get('action'))
    ex=pd.concat(exposure_all);active=pd.concat(active_all);dr=pd.concat(levels,ignore_index=True)
    br,events=summary(ex,active);long=pd.DataFrame(detail)
    for group in GROUPS:assert len(ex[ex.Group==group])==N,group
    dd=dr[dr.Group=='D2'].copy();stats,fit=statistics(dd)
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
    ds=mains[mains.Group=='D2'].copy()
    cons=stats.groupby('Agent_ID').Classification.agg(lambda v:consistency(list(v))).rename('consistency').reset_index()
    ds=ds.merge(cons,on='Agent_ID');dmeans=stats.groupby('Agent_ID',as_index=False).mean(numeric_only=True)
    book('21_D2_RPI_Agent_Summary',agents=ds.merge(dmeans,on='Agent_ID'),runs=stats,trends=fit)
    book('27_Run_Consistency',agents=cons,runs=stats[['Agent_ID','Run','Delta_RPI','Classification']]);book('30_Threshold_Sensitivity',results=sens)
    layers_m=rates(ret,['layer']);aged=rates(ret,['older_than_five']);signs=rates(ret,['gain_loss','kind']);kind=rates(ret,['kind'])
    keycounts=ret.groupby(key,as_index=False).agg(offers=('injected','sum'),citations=('cited','sum'))
    for label,mask in [('old',ret.older_than_five),('reflection',ret.kind.eq('reflection')),('chat',ret.kind.eq('chat')),('gain',ret.gain_loss.eq('gain')),('loss',ret.gain_loss.eq('loss'))]:
        keycounts=keycounts.join(ret[mask].groupby(key).cited.sum().rename(label+'_cites'),on=key)
    beh=ex[ex.Group=='D2'].merge(keycounts,on=key,how='left',validate='one_to_one').merge(base[['Agent_ID','Original_Risk_Group','Age_Group']],on='Agent_ID')
    cols=['offers','citations','old_cites','reflection_cites','chat_cites','gain_cites','loss_cites'];beh[cols]=beh[cols].fillna(0)
    beh['cited_any']=beh.citations.gt(0);beh['cited_old']=beh.old_cites.gt(0);beh['cited_reflection']=beh.reflection_cites.gt(0)
    beh['recent_pnl']=np.select([beh.previous_five_day_return_pct>1e-6,beh.previous_five_day_return_pct< -1e-6],['gain','loss'],default='flat')
    by=beh.groupby(['recent_pnl','cited_old','cited_reflection','action'],dropna=False,as_index=False).agg(days=('Day','size'),mean_active_pp=('trade_induced_pp','mean'),mean_risk=('risk_annual_pct','mean'))
    book('22_Memory_Analysis',layer=layers_m,age=aged,sign=signs,kind=kind,by_persona=rates(ret,['Original_Risk_Group','layer']),final_inventory=end.groupby(['kind','layer','active'],as_index=False).size())
    book('23_Memory_Behavior_Analysis',association=by,days=beh[key+cols+['date','action','recent_pnl','trade_induced_pp','risk_annual_pct']])
    book('28_Profit_Loss_Behavior_Analysis',agent_runs=events,by_experience=by)
    roll=ex.groupby(['Group','Agent_ID','Run']).agg(risk_annual_pct=('risk_annual_pct','mean'),trade_induced_pp=('trade_induced_pp','mean'),Sharpe=('return_daily_pct',lambda x:np.sqrt(252)*x.mean()/x.std() if x.std()>0 else np.nan))
    roll=roll.join(per.set_index(['Group','Agent_ID','Run'])[['Delta_RPI','delta_risk','delta_active']]).reset_index().rename(columns={'Agent_ID':'agent_id','Run':'run_id'})
    long=long.merge(roll,on=['Group','agent_id','run_id'],validate='one_to_one')
    effects=[]
    for a,b in [('C','D2'),('D1','D2'),('A','D2'),('B','D2'),('C','D1'),('A','D1'),('B','D1'),('A','B'),('B','C'),('A','C')]:
        f=long[long.Group.isin([a,b])].copy();f.Group=f.Group.map({a:'A',b:'B'})
        res,pairs=inference(f);res.insert(0,'contrast',b+' minus '+a);effects.append(res)
    eff=pd.concat(effects).rename(columns={'mean_B_minus_A':'mean_difference'})
    means=long.groupby('Group').mean(numeric_only=True).T.reset_index().rename(columns={'index':'metric'})
    book('24_A_B_C_D1_D2_Comparison',paired=eff,group_means=means,accounts=long)
    for group,file in [('Original_Risk_Group','25_Risk_Group_Analysis'),('Age_Group','26_Age_Group_Analysis')]:
        agg=mains.groupby(['Group',group],as_index=False).agg(n_agents=('Agent_ID','size'),delta_RPI=('delta_RPI','mean'),delta_risk=('delta_risk','mean'),active=('active_total','mean'))
        book(file,groups=agg,memory=rates(ret,[group,'layer']))
    book('29_Disposition_Effect',opportunities=long[['Group','agent_id','run_id','realized_gain','paper_gain','realized_loss','paper_loss','PGR','PLR']],paired=eff[eff.metric.isin(['PGR','PLR'])])
    bq=pd.read_excel(B/'29_Questionnaire_Behavior_Validation.xlsx',sheet_name='agents')[['agent_id','GL_mean','KYC_mean']].drop_duplicates()
    qq=long.groupby(['Group','agent_id'],as_index=False).mean(numeric_only=True).merge(bq,on='agent_id',validate='many_to_one')
    book('31_Questionnaire_Behavior_Validation',posthoc=qq,rank_correlations=qq.groupby('Group')[['GL_mean','KYC_mean','filled_orders','risk_annual_pct']].corr(method='spearman').reset_index())
    # ---------------- chat deliverables ----------------
    bases=base[['Agent_ID','Original_Risk_Group','Age_Group']]
    expo=expo.merge(bases.rename(columns={'Agent_ID':'observer_id'}),on='observer_id',how='left')
    dayf=dayf.merge(bases.rename(columns={'Agent_ID':'observer_id'}),on='observer_id',how='left')
    posts=posts.merge(bases.rename(columns={'Agent_ID':'author_id'}),on='author_id',how='left')
    lay=ca.layers(expo,posts)
    per_run=pd.concat([ca.layers(expo[expo.run_id==r],posts[posts.run_id==r],runs=1).assign(run_id=r) for r in RUNS])
    c_all=expo[expo.citable];d_all=dayf[dayf.n_offered>0]
    r_all=pd.DataFrame([dict(messages_offered=len(c_all),messages_cited=int(c_all.cited.sum()),message_citation_rate=c_all.cited.mean(),
                             agent_days_with_messages=len(d_all),agent_days_citing=int((d_all.n_valid_cited>0).sum()),
                             agent_day_citation_share=(d_all.n_valid_cited>0).mean(),mean_cited_per_day=d_all.n_valid_cited.mean(),
                             mean_cited_per_citing_day=d_all[d_all.n_valid_cited>0].n_valid_cited.mean(),days_at_cap_5=int((d_all.n_valid_cited==chat.MAX_CITE).sum()))])
    r_run=ca.rates(expo,dayf,['run_id']);r_obs=ca.rates(expo,dayf,['observer_id'])
    r_risk=ca.rates(expo,dayf,['Original_Risk_Group']);r_age=ca.rates(expo,dayf,['Age_Group']);r_day=ca.rates(expo,dayf,['Day'])
    infl=ca.author_influence(expo,posts).merge(bases.rename(columns={'Agent_ID':'author_id'}),on='author_id',how='left')
    infl_risk=expo[expo.citable].merge(bases.rename(columns={'Agent_ID':'author_id','Original_Risk_Group':'author_risk_group','Age_Group':'author_age_group'}),on='author_id')
    risk_pair=infl_risk.groupby(['Original_Risk_Group','author_risk_group']).cited.agg(['size','sum','mean']).reset_index().rename(columns={'Original_Risk_Group':'observer_risk_group','size':'messages_offered','sum':'messages_cited','mean':'citation_rate'})
    mat=ca.citation_matrix(expo).reset_index()
    al=ca.alignment(expo,acts['D2'])
    pairs={'D2 全部成員配對（同 Run 同日）':ca.pseudo_pairs(acts['D2']),'D1 全部成員配對':ca.pseudo_pairs(acts['D1']),'C 全部成員配對（無社交資訊）':ca.pseudo_pairs(acts['C'])}
    align=pd.concat([ca.align_summary(al[al.cited],[]).assign(Group='D2 觀察者 vs 其引用訊息的作者'),ca.align_summary(al[~al.cited],[]).assign(Group='D2 觀察者 vs 看到但未引用的作者')]+
                    [ca.align_summary(f,[]).assign(Group=k) for k,f in pairs.items()])
    align_risk=ca.align_summary(al,['Original_Risk_Group','cited'])
    herd=pd.concat([ca.herding(acts[g],g) for g in GROUPS],ignore_index=True)
    herd_sum=herd.groupby('Group',as_index=False)[['pair_same_action','pair_same_action_symbol_trading','largest_action_share','hold_share','buy_share','sell_share']].mean()
    herd_run=herd.groupby(['Group','run_id'],as_index=False)[['pair_same_action','pair_same_action_symbol_trading','largest_action_share','hold_share']].mean()
    herd_day=herd.groupby(['Group','Day'],as_index=False)[['pair_same_action','largest_action_share','hold_share']].mean()
    cm_inv,cm_use=ca.chat_memory(end,ret)
    inval=dayf[~dayf.citation_valid&dayf.decision_valid][['observer_id','run_id','trade_date','raw_cited','invalid_cited','n_offered']]
    defs=pd.DataFrame([
        dict(term='訊息位置',definition='觀察者 × 交易日（60 日）× Run × 其他 24 位成員；理論 25×60×3×24=108,000；三個 Run 共用同一群組與市場路徑，非獨立樣本'),
        dict(term='有效發言',definition='同一 Run 同一交易日、決策前所寫的 ≤60 字訊息，通過字數、關鍵詞與「數字＋單位」檢查；未通過者以「（訊息未通過檢查）」呈現、沒有訊息 ID'),
        dict(term='實際提供',definition='有效發言的訊息 ID 出現在觀察者 prompt，並列入 used_chat_message_ids 的 enum'),
        dict(term='有效引用',definition='used_chat_message_ids 中屬本次提供、無重複且不超過 5 則的訊息 ID；違規時該日不承認任何聊天引用'),
        dict(term='逐則引用率',definition='有效引用則數 ÷ 實際提供的可引用訊息則數'),
        dict(term='當日有引用比例',definition='至少引用一則的 Agent-Day ÷ 當日至少有一則可引用訊息的 Agent-Day'),
        dict(term='聊天記憶',definition='有效引用的訊息寫成觀察者自己 FinMem 的一則 Shallow 記憶（kind=chat，C{日}）；之後與其他記憶一樣可被檢索、引用與升級'),
        dict(term='方向一致',definition='觀察者第 t 日行動 = 作者同日（看過群組後）的實際行動；same_action_all 含 HOLD；author_trade 只計作者 BUY/SELL'),
        dict(term='成員配對基準',definition='同 Run 同日所有有序成員配對的相同指標；C 組未看到任何社交資訊，代表共同市場資料造成的相似度'),
        dict(term='群體一致度',definition='每 Run 每交易日 25 人的 300 個無序配對中行動相同的比例，與單一行動的最大占比；A/B/C/D1/D2 同法計算'),
        dict(term='注意',definition='相似度只能描述；作者與觀察者同日都看過群組，無法分辨誰影響誰；沒有引用不代表未受影響')])
    book('D2組聊天曝光與引用',definitions=defs,layers=lay,layers_by_run=per_run,overall=r_all,by_run=r_run,by_observer=r_obs,by_author=infl,
         by_risk_group=r_risk,by_age_group=r_age,risk_group_pairs=risk_pair,by_day=r_day,observer_author_rate=mat,alignment=align,alignment_by_risk=align_risk,
         herding_summary=herd_sum,herding_by_run=herd_run,herding_by_day=herd_day,chat_memory_inventory=cm_inv,chat_memory_use=cm_use,invalid_citations=inval,agent_days=dayf)
    fdet=ca.filter_detail(posts)
    fsum=fdet.groupby(['rule','literal_reading'],dropna=False).size().rename('posts').reset_index()
    fsum['share_of_filtered']=fsum.posts/max(1,len(fdet))
    status_run=posts.groupby(['run_id','status']).size().unstack(fill_value=0).reset_index()
    status_day=posts.groupby(['Day','status']).size().unstack(fill_value=0).reset_index()
    status_author=posts.groupby(['author_id','status']).size().unstack(fill_value=0).reset_index()
    status_risk=posts.groupby(['Original_Risk_Group','status']).size().unstack(fill_value=0).reset_index()
    chars=posts[posts.status.eq('valid')].chars.describe().rename('valid_post_chars').reset_index()
    mention,mention_rows=ca.code_mentions(posts,codes)
    tokens=pd.DataFrame([dict(kind='post',n=posts.prompt_tokens.notna().sum(),max=posts.prompt_tokens.max(),p99=posts.prompt_tokens.quantile(.99),mean=posts.prompt_tokens.mean(),memory_pops=int(posts.memory_pops.sum())),
                         dict(kind='decision',n=len(dayf),max=dayf.prompt_tokens.max(),p99=dayf.prompt_tokens.quantile(.99),mean=dayf.prompt_tokens.mean(),memory_pops=int(dayf.memory_pops.sum()))])
    book('D2組發言內容',status_by_run=status_run,status_by_day=status_day,status_by_author=status_author,status_by_risk_group=status_risk,
         filtered_summary=fsum,filtered_detail=fdet,valid_post_length=chars,product_mentions=mention,product_mention_rows=mention_rows,prompt_tokens=tokens,posts=posts)
    # ---- paired comparisons: same agent, run and session
    eff_cd=eff[eff.contrast.eq('D2 minus C')];eff_dd=eff[eff.contrast.eq('D2 minus D1')]
    cd,cd_day,cd_agent,cd_cross=paired(ex,dr,'C','D2')
    book('CD2配對比較',account_paired_D2_minus_C=eff_cd,by_agent=cd_agent,by_day=cd_day,action_crosstab=cd_cross,daily_pairs=cd)
    dd2,dd_day,dd_agent,dd_cross=paired(ex,dr,'D1','D2')
    book('D1D2配對比較',account_paired_D2_minus_D1=eff_dd,by_agent=dd_agent,by_day=dd_day,action_crosstab=dd_cross,daily_pairs=dd2)
    gm=long.groupby('Group').agg(**{m:(m,'mean') for m in ['cumulative_return_pct','max_drawdown_pct','risk_annual_pct','volatility_daily_pct','filled_orders','turnover_pct','cash_pct','stock_pct','equity_etf_pct','bond_etf_pct','Sharpe','trade_induced_pp','Delta_RPI']}).reset_index()
    gm['Group']=pd.Categorical(gm.Group,GROUPS);gm=gm.sort_values('Group');gm['Group']=gm.Group.astype(str)
    book('A_B_C_D1_D2整體比較',group_means=gm,paired_contrasts=eff,herding=herd_sum,accounts=long)
    # ---- 25 agents
    acc=long[long.Group=='D2'].groupby('agent_id',as_index=False)[['cumulative_return_pct','max_drawdown_pct','risk_annual_pct','filled_orders','turnover_pct','cash_pct','Sharpe']].mean().rename(columns={'agent_id':'Agent_ID'})
    mem=ret[ret.injected].groupby('Agent_ID').agg(memory_offered=('injected','sum'),memory_cited=('cited','sum')).reset_index()
    obs=r_obs.rename(columns={'observer_id':'Agent_ID'})[['Agent_ID','messages_offered','messages_cited','message_citation_rate','agent_day_citation_share']]
    auth=infl.rename(columns={'author_id':'Agent_ID'})[['Agent_ID','valid_posts','filtered_posts','times_cited','distinct_citers','citation_rate']].rename(columns={'times_cited':'own_messages_cited_by_others','citation_rate':'own_message_citation_rate'})
    agent25=ds[['Agent_ID','Original_Risk_Group','Age_Group','Baseline_RPI','delta_RPI','delta_risk','active_total','classification','consistency']].merge(acc,on='Agent_ID').merge(obs,on='Agent_ID',how='left').merge(auth,on='Agent_ID',how='left').merge(mem,on='Agent_ID',how='left')
    cdag=cd_agent.rename(columns=lambda c:'CD2_'+c if c!='Agent_ID' else c)
    book('D2組25位Agent摘要',agents=agent25.merge(cdag,on='Agent_ID',how='left'),runs=stats)
    data_dictionary()
    import figures_d2
    figures_d2.figures(dd,ds,long,expo,dayf,posts,infl,al,align,herd_day,cd,r_day,gm)
    errs=errors.groupby('type').size().to_dict()
    addcount=len({(a['agent_id'],a['run_id'],a['trade_date']) for a in addenda})
    write_reports(lay,r_all,align,herd_sum,eff,gm,errs,addenda,addcount,decisions,r_risk,fsum,posts,cm_use,infl,tokens)
    manifest()
def data_dictionary():
    rows=[]
    def add(f,c,d):rows.append(dict(file=f,column=c,description=d))
    for c,d in [('observer_id','看訊息的 Agent（研究端真實 ID）'),('run_id','R1/R2/R3'),('trade_date','決策日（發言與決策同日）'),('Day','1–60'),('alias','作者在群組的代號 成員01–25（全員、全 Run 相同）'),
                ('author_id','作者真實 ID（模型不可見）'),('post_status','作者發言狀態 valid / filtered / invalid'),('message_id','訊息 ID；未通過檢查者為空'),('citable','有可引用訊息 ID'),
                ('cited','模型明確且有效引用'),('decision_valid','觀察者當日決策通過格式驗證'),('citation_valid','觀察者當日聊天引用全部合法')]:
        add('38_Chat_Message_Exposure.csv',c,d)
    for c,d in [('own_post_status','觀察者自己當日發言狀態'),('n_offered','當日可引用訊息數（最多 24）'),('n_valid_cited','有效引用數（最多 5）'),('raw_cited','模型原始 used_chat_message_ids'),
                ('invalid_cited','非本次提供的 ID'),('chat_memory','當日寫入的聊天記憶 ID（C{日}）'),('memory_pops','因 context 超長移除的記憶數'),('prompt_tokens','決策 prompt_eval_count'),('n_memory_offered','提供的長期記憶數')]:
        add('39_Chat_Agent_Day_Log.csv',c,d)
    for c,d in [('message','模型原始發言（含未通過檢查者；未通過者其他人看不到原文）'),('status','valid / filtered / invalid'),('reason','未通過原因：keyword X 或 number with unit X'),
                ('chars','字數'),('prompt_tokens','發言 prompt_eval_count'),('eval_count','發言輸出 tokens')]:
        add('40_Chat_Posts.csv',c,d)
    for c,d in [('sha256','快照 JSON SHA256（含 25 則發言的來源 SHA256）'),('created_utc','建立時間；續跑重用並核對')]:add('41_Chat_Snapshots.csv',c,d)
    for c,d in [('text','群組中實際呈現的文字（未通過者為固定字樣）'),('snapshot_sha256','所屬快照')]:add('42_Chat_Messages.csv',c,d)
    add('44_Execution_Order.csv','agent_order','當日發言與決策的成員順序（正式為 A01→A25）')
    for f,d in [('07–19','與 C 組同名欄位，資料來自 D2 組資料庫'),('15_Daily_Decisions.csv','decision 欄含 used_memory_ids 與 used_chat_message_ids'),
                ('chat_roster.csv','成員代號與排序 SHA256'),('configs/chat_spec.json','聊天規格（中性句、系統提示、過濾規則）')]:add(f,'*',d)
    rows.append(dict(file='CD2配對比較.xlsx / D1D2配對比較.xlsx',column='*_diff',description='同一 Agent、Run、交易日 D2 減 C（或 D2 減 D1）'))
    with pd.ExcelWriter(HERE/'D2_Data_Dictionary.xlsx') as w:
        pd.DataFrame(rows).to_excel(w,sheet_name='columns',index=False)
def fmt(x,n=2):
    return 'NA' if x is None or (isinstance(x,float) and not np.isfinite(x)) else f'{x:.{n}f}'
def write_reports(lay,r_all,align,herd_sum,eff,gm,errs,addenda,addcount,decisions,r_risk,fsum,posts,cm_use,infl,tokens):
    cfg=read(HERE/'01_D2_V4_Experiment_Config.json');frozen=read(HERE/'configs/formal_freeze.json')
    ov=r_all.iloc[0];st=posts.status.value_counts()
    lines=['# D2 組方法學（FinMem + 25 人群組聊天，D2_CHAT_V1）','',f'- 實驗 {EXP}；執行 {EXEC}；C 組參照 {cfg.get("C_execution_id","")}；D1 參照 {D1.name}（結果保留，未修改）。',
           '- 與 C 組相同：25 位 Persona、市場快照、標的池、60 個交易日、初始帳戶、零股、成交價、費稅、模型、溫度、三個 Run 的 seed、FinMem、反思週期、動態風險係數與 RPI。詳見 03_CD2_Compatibility_Report.xlsx。',
           '- 處理差異：每個交易日收盤後、決策前，25 人各發一則 ≤60 字訊息（發言時看不到任何人的發言）；25 則都完成後建立不可變快照，再各自看其他 24 則後決策。',
           '- 推論參數：num_ctx 8192、num_predict 768（C 為 4096／384），讓 24 則訊息不必截斷帳戶、市場、人格或記憶；發言、交易與反思請求一律適用。凍結解析器的總長檢查依 8192 套用。',
           f'- 中性提示：{chat.NEUTRAL}',
           f'- 發言規則：{chat.POST_SYSTEM}',
           f'- 過濾：關鍵詞 {"、".join(chat.KEYWORDS)}，或「數字＋金額／股數單位」（正則 {chat.NUMBER_UNIT.pattern}）；未通過者在群組顯示「{chat.FILTERED}」，沒有訊息 ID。',
           f'- 引用：used_chat_message_ids 與 used_memory_ids 分開驗證；最多 {chat.MAX_CITE} 則。有效引用的訊息寫成觀察者自己 FinMem 的一則 Shallow 聊天記憶（kind=chat），隔日起可被檢索；沒引用就不寫。',
           '- 群組訊息不進入檢索查詢，也不修改 Persona、風險值、beta 或 RPI。',
           '- 成員代號：SHA256("D2_CHAT_V1|"+agent_id) 升冪排序為 成員01–25，全員、全 Run 相同；模型看不到真實 ID。',
           '- 推論單位為 25 位人格；三個 Run 為重複測量；4,500 個 Agent-Day、4,500 則發言與 108,000 個訊息位置都不是獨立樣本。相似度只作描述。']
    (HERE/'32_D2_Methodology.md').write_text('\n'.join(lines)+'\n','utf8')
    p=frozen['pilot']
    au=['# D2 組稽核','',f'- 正式：4,500 個唯一 Agent-Day（每 Run 1,500）、450 次反思、4,500 則發言、180 個快照；完整性檢查 ok。',
        f'- 前測（獨立資料庫，25 人 × 12 日）：{p["valid_pilot_days"]} 個 Agent-Day、{p["posts"]} 則發言（{json.dumps(p["post_status"],ensure_ascii=False)}）、{p["snapshots"]} 個快照；第 1 日正序、第 2 日反序、第 3 日隨機，群組內容一致；中斷於第 37 筆後續跑、重跑無新增；最大 prompt tokens 決策 {p["max_prompt_tokens"]}、發言 {p["max_post_tokens"]}（上限 {p["prompt_limit"]}）；記憶移除 {p["memory_pops"]} 次。',
        '- 前測紀錄（皆保留於 tests/）：',
        '  - 第 1 次（pilot_chat_attempt1_*）：A05 2026-07-17 一次列出全部 21 則訊息 ID，輸出在 384 tokens 截斷。使用者決定引用上限 5 則並將 num_predict 提高為 768。',
        '  - 第 2 次（pilot_chat_attempt2_*）：A16 2026-07-22 完整回答（3,975＋158 tokens，done_reason=stop）被 A 組凍結解析器寫死的 4,096 總長檢查誤判。改由 D2 以 num_ctx 8192 套用同一規則，凍結程式不修改。',
        '  - 第 3 次（tests/pilot_chat）：300/300 完成、零錯誤；前測檢查原本要求聊天記憶結束時仍為 Shallow，誤擋 FinMem 正常升級；改以升級紀錄核對（從 Shallow 起逐級升級）後通過。決策與聊天程式未變，前測資料原地保留。',
        f'- 錯誤紀錄：{json.dumps(errs,ensure_ascii=False)}（REJECTED 為拒單，INVALID_* 為格式或引用無效，原始回覆皆保留）。',
        f'- 反思補答：{addcount} 次反思使用 C 組核准補答規則。']
    for a in addenda:au.append(f'  - {a["agent_id"]} {a["run_id"]} {a["trade_date"]}：{a["file"]} {a["reason"]}')
    au+=[f'- 發言：{json.dumps(st.to_dict(),ensure_ascii=False)}。過濾規則為字面比對，未通過的原因分類如下（literal_reading 為依前後文字的規則判讀，非人工審查）：','',fsum.to_string(index=False),'',
         '- 凍結檔案雜湊見 configs/formal_freeze.json；群組名單雜湊見 chat_SHA256SUMS.txt。']
    (HERE/'33_D2_Audit_Report.md').write_text('\n'.join(au)+'\n','utf8')
    (HERE/'34_D2_Execution_Report.md').write_text(f'# D2 組執行結果\n\n{EXP}\n\n{EXEC}\n\n{HERE}\n\n'+decisions.groupby(['run_id','action'],dropna=False).size().to_string()+'\n\nprompt tokens\n\n'+tokens.to_string(index=False)+'\n','utf8')
    def eline(contrast,metric):
        r=eff[(eff.contrast==contrast)&(eff.metric==metric)]
        if not len(r):return f'- {contrast} {metric}: NA'
        r=r.iloc[0];return f'- {contrast} {metric}: 平均差 {fmt(r.mean_difference,3)}，95% CI [{fmt(r.get("ci_cluster_low"),3)}, {fmt(r.get("ci_cluster_high"),3)}]，cluster p {fmt(r.get("cluster_p"),4)}'
    ms=['cumulative_return_pct','max_drawdown_pct','risk_annual_pct','trade_induced_pp','filled_orders','turnover_pct','stock_pct','equity_etf_pct','cash_pct','Sharpe','Delta_RPI']
    rr=['# D2 組研究報告（FinMem + 25 人群組聊天）','','## 發言與曝光','',lay.to_string(index=False),'',
        f'逐則引用率 {fmt(100*ov.message_citation_rate,1)}%（{int(ov.messages_cited)}/{int(ov.messages_offered)}）；有可引用訊息的 Agent-Day 中，有引用者 {fmt(100*ov.agent_day_citation_share,1)}%（{int(ov.agent_days_citing)}/{int(ov.agent_days_with_messages)}）；有引用的日子平均引用 {fmt(ov.mean_cited_per_citing_day,2)} 則，達上限 5 則者 {int(ov.days_at_cap_5)} 天。','',
        '依觀察者原始風險組：','',r_risk[['Original_Risk_Group','messages_offered','messages_cited','message_citation_rate','agent_day_citation_share']].to_string(index=False),'',
        '最常被引用的作者（前 5）：','',infl.head(5)[['author_id','valid_posts','times_cited','distinct_citers','citation_rate']].to_string(index=False),'',
        '聊天記憶：','',cm_use.to_string(index=False),'',
        '## 與同日作者行動的相似度（描述性）','',align.to_string(index=False),'',
        '作者與觀察者同日都看過群組後才決策，無法分辨誰影響誰；C 組成員配對代表共同市場資料造成的相似度基準。','',
        '## 群體一致度（每 Run 每日 25 人）','',herd_sum.to_string(index=False),'',
        '## C/D2 配對（同一 Agent、Run、交易日；推論單位為人格）','']+[eline('D2 minus C',m) for m in ms]+['','## D1/D2 配對','']+[eline('D2 minus D1',m) for m in ms]+[
        '','## A/B/C/D1/D2 平均','',gm.to_string(index=False),'',
        '## 限制','','- 三個 Run 共用同一市場路徑與同一群組；訊息位置不是獨立樣本。','- 沒有引用不代表沒有影響；與他人行動相同也不代表受到影響。',
        f'- 過濾規則為字面比對：{int(st.get("filtered",0))} 則未通過，其中部分是市場成交量或價位（如「24萬手」），被誤判為個人財務數字；這些訊息在群組中以固定字樣呈現，程式已凍結故未修改，分類見 33_D2_Audit_Report.md。',
        '- D2 的 num_ctx／num_predict 與 C 不同（8192／768 vs 4096／384），C/D2 差異包含此設定與聊天兩者，無法完全分離。','- 多重比較未校正的 p 值僅供探索。']
    (HERE/'35_D2_Research_Report.md').write_text('\n'.join(rr)+'\n','utf8')
def manifest():
    rows=[]
    for path in sorted(HERE.rglob('*')):
        rel=path.relative_to(HERE)
        if not path.is_file() or any(x in {'.venv_d2','__pycache__','.pytest_cache','mpl_cache','cache','exports'} for x in rel.parts) or path.name in {'36_D2_File_Manifest.csv','37_D2_SHA256SUMS.txt','workflow.log','embed_service.log'} or path.suffix=='.lock':continue
        hh=hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda:stream.read(1048576),b''):hh.update(block)
        rows.append(dict(path=rel.as_posix(),bytes=path.stat().st_size,sha256=hh.hexdigest()))
    m=HERE/'36_D2_File_Manifest.csv';pd.DataFrame(rows).to_csv(m,index=False,encoding='utf-8-sig')
    (HERE/'37_D2_SHA256SUMS.txt').write_text('\n'.join(r['sha256']+'  '+r['path'] for r in rows)+'\n'+sha(m)+'  '+m.name+'\n')
if __name__=='__main__':report()
