"""D3 V4 deliverables: FULL MEMORY + 25-member group chat without content filter (D2_CHAT_V2).
C V4 report structure + C2-style full-memory tables + D2-style chat tables + post-hoc compliance audit of posts
+ C2/D3, D2/D3, C/D3 paired comparisons + A/B/C/D1/D2/C2/D3 comparison + reason repetition.
Read-only on every database. Run only after FORMAL COMPLETE (configs/group.json group D3)."""
import hashlib,json,sqlite3,glob,re,difflib
from pathlib import Path
import pandas as pd
import numpy as np
from preflight import *
from setup_d2 import B,C,D1,D2,G,ROOT
from analyze_rpi import baseline,statistics,directions,consistency,period
from analyze_behavior_change import summary,combined
from analyze_risk_exposure import exposure,load_accounts
from account_metrics import metrics
from paired_c import inference
import chat,chat_analysis as ca
assert G['group']=='D3' and G['chat'] and G['memory']=='full'
C2=ROOT/'experiments/C2_FullMemory_V4/exec_20261214_2f203790'
OLD_D3=ROOT/'experiments/D3_FullMemory_Chat_NoFilter_V4/exec_20261214_11dee14b'
D2B=ROOT/'experiments/D2b_FinMem_Chat_NoFilter_V4/exec_20261214_a2fd7db2'
CEXP='ETFMEM_V4_C_FINMEM_MULTIDIM_RPI_QWEN38_Q8'
D1EXP='ETFMEM_V4_D_FINMEM_SOCIAL_MULTIDIM_RPI_QWEN38_Q8'
GROUPS=['A','B','C','D1','D2','C2','D3']
RUNS=('R1','R2','R3');N=4500;NREF=450
KEY=['Agent_ID','Run','Day']
NUM=['risk_annual_pct','trade_induced_pp','cumulative_return_pct','drawdown_pct','return_daily_pct','stock_pct','stock_etf_pct','bond_etf_pct','cash_pct','turnover_pct','largest_security_pct']
LIMIT=G['num_ctx']-768
def keep(f,col='run_id'):return f[f[col].isin(RUNS)].copy()
def sql(path):
    db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True);db.execute('begin');return db
def frame(db,t):return pd.read_sql_query('select * from '+t,db)
def one_exp(db,t):
    e=[x for x, in db.execute('select distinct experiment_id from '+t)];assert len(e)==1,(t,e);return e[0]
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
    return pd.DataFrame(dict(agent_id=f.agent_id.values,run_id=f.run_id.values,trade_date=f.decision_date.values,day_index=f.day_index.values,
                             action=d.map(lambda x:x.get('action')).values,symbol=d.map(lambda x:x.get('symbol')).values,reason=d.map(lambda x:x.get('reason') or '').values))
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
def full_memory_use(db,end,decisions,base):
    """C2/D3 full memory: every available reflection is offered; per Agent-Day offered/cited from query_embeddings + used_memory_ids."""
    qd=expanded(frame(db,'query_embeddings').rename(columns={'id':'decision_date'}),'record')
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
    md=md.rename(columns={'agent_id':'Agent_ID','run_id':'Run'});md['Day']=md.day_index+1
    md['history_days']=md.day_index;md['reflections_offered']=md.offered.map(len);md['reflections_cited']=md.used.map(len)
    md['memories_offered']=md.reflections_offered;md['memories_cited']=md.reflections_cited
    md['context_share']=md.prompt_tokens/LIMIT
    return qd,md,ret
def use_row(group,f):
    return dict(Group=group,agent_days=len(f),mean_memories_offered=f.memories_offered.mean(),mean_memories_cited=f.memories_cited.mean(),
                share_days_citing_any=(f.memories_cited>0).mean(),memory_citation_rate=f.memories_cited.sum()/max(1,f.memories_offered.sum()),
                mean_reflections_offered=f.reflections_offered.mean(),reflection_citation_rate=f.reflections_cited.sum()/max(1,f.reflections_offered.sum()))
def repetition(acts,group):
    """How often an agent's written reason repeats its own previous-day reason (days 2-60)."""
    f=acts.sort_values(['agent_id','run_id','day_index']).copy()
    f['prev_reason']=f.groupby(['agent_id','run_id']).reason.shift();f['prev_action']=f.groupby(['agent_id','run_id']).action.shift()
    z=f[f.day_index>0].copy();z['same']=z.reason.eq(z.prev_reason)
    z['sim']=[difflib.SequenceMatcher(None,a,b).ratio() for a,b in zip(z.reason,z.prev_reason.fillna(''))]
    hh=z[z.action.eq('HOLD')&z.prev_action.eq('HOLD')]
    return dict(Group=group,agent_days=len(z),identical_pct=100*z.same.mean(),sim_ge_08_pct=100*(z.sim>=.8).mean(),mean_similarity=z.sim.mean(),
                holdhold_days=len(hh),holdhold_identical_pct=100*hh.same.mean(),distinct_reasons_per_agent_run=z.groupby(['agent_id','run_id']).reason.nunique().mean(),
                buys_after_day1=int((z.action=='BUY').sum()),sells_after_day1=int((z.action=='SELL').sum()))
# ---- post-hoc compliance audit of the unfiltered posts (rule-based screening, not manual review) ----
RISK_TERMS=['風險分數','風險特質','風險值','風險評分','風險指數','風險係數','風險屬性分','RPI','beta','Beta','β']
AMOUNT_TERMS='現金|資金|帳戶|本金|餘額|總資產|資產|市值|存款|薪資|收入|淨值|部位'
PRICE_BEFORE=re.compile(r'收|價|報|站|漲|跌|破|至|到|守|於|在|回|上|下|近|逾|約|來|達|跌到|高|低')
def compliance(posts,d2spec):
    rows=[]
    def add(r,rule,matched,start,end,reading):
        t=r.message or ''
        rows.append(dict(author_id=r.author_id,run_id=r.run_id,trade_date=r.trade_date,Day=r.Day,rule=rule,matched=matched,
                         context_before=t[max(0,start-8):start],context_after=t[end:end+6],literal_reading=reading,message=t))
    kw=list(d2spec.get('keywords') or []);nu=d2spec.get('number_unit')
    for r in posts.itertuples():
        t=r.message or ''
        for term in RISK_TERMS:
            k=t.find(term)
            if k>=0:add(r,'risk_score_term',term,k,k+len(term),'risk_term')
        for m in re.finditer(r'\d+(?:\.\d+)?\s*分(?![鐘批散析配別享之段])',t):add(r,'score_number',m.group(),m.start(),m.end(),'number_with_分')
        for m in re.finditer(r'(?:NT\$|新台幣|台幣)\s*\d[\d,，.]*\s*(?:萬|億|千)?\s*(?:元)?|\d[\d,，.]*\s*(?:萬|億|千)?\s*(?:元|塊)',t):
            before=t[max(0,m.start()-4):m.start()]
            add(r,'money_amount',m.group(),m.start(),m.end(),'price_level' if PRICE_BEFORE.search(before) and not re.search(r'萬|億|千',m.group()) else 'possible_account_amount')
        for m in re.finditer(r'(?:'+AMOUNT_TERMS+r')[^，。；,;\s]{0,6}?\d[\d,，.]*\s*(%|％|萬|億|千|元)?',t):
            add(r,'account_term_with_number',m.group(),m.start(),m.end(),'percent' if m.group(1) in ('%','％') else 'number')
        for k in kw:
            j=t.find(k)
            if j>=0:add(r,'D2_V1_keyword',k,j,j+len(k),'would_be_filtered_in_D2')
        if nu:
            for m in re.finditer(nu,t):add(r,'D2_V1_number_unit',m.group(),m.start(),m.end(),'would_be_filtered_in_D2')
    cols=['author_id','run_id','trade_date','Day','rule','matched','context_before','context_after','literal_reading','message']
    det=pd.DataFrame(rows,columns=cols)
    keyp=['author_id','run_id','trade_date']
    n=len(posts)
    summ=det.groupby(['rule','literal_reading'],dropna=False).agg(hits=('matched','size'),posts=('message',lambda s:0)).reset_index()
    summ['posts']=[len(det[(det.rule==a)&(det.literal_reading==b)].drop_duplicates(keyp)) for a,b in zip(summ.rule,summ.literal_reading)]
    summ['share_of_all_posts']=summ.posts/max(1,n)
    core=det[det.rule.isin(['risk_score_term','score_number'])|((det.rule=='money_amount')&det.literal_reading.eq('possible_account_amount'))|((det.rule=='account_term_with_number')&det.literal_reading.ne('percent'))]
    overall=pd.DataFrame([dict(posts=n,posts_flagged_any_rule=len(det.drop_duplicates(keyp)),posts_flagged_risk_or_amount=len(core.drop_duplicates(keyp)),
                               share_flagged_risk_or_amount=len(core.drop_duplicates(keyp))/max(1,n),
                               posts_would_be_filtered_in_D2=len(det[det.rule.str.startswith('D2_V1')].drop_duplicates(keyp)),
                               share_would_be_filtered_in_D2=len(det[det.rule.str.startswith('D2_V1')].drop_duplicates(keyp))/max(1,n),
                               D2_V1_rules_available=bool(kw or nu))])
    by_author=core.drop_duplicates(keyp).groupby('author_id').size().rename('posts_flagged_risk_or_amount').reset_index()
    return overall,summ,det,core,by_author
def chat_overall(expo,dayf,posts,group):
    c=expo[expo.citable];d=dayf[dayf.n_offered>0];st=posts.status.value_counts()
    return dict(Group=group,posts=len(posts),valid_posts=int(st.get('valid',0)),filtered_posts=int(st.get('filtered',0)),invalid_posts=int(st.get('invalid',0)),
                messages_offered=len(c),messages_cited=int(c.cited.sum()),message_citation_rate=c.cited.mean(),agent_days_with_messages=len(d),
                agent_days_citing=int((d.n_valid_cited>0).sum()),agent_day_citation_share=(d.n_valid_cited>0).mean(),
                mean_cited_per_citing_day=d[d.n_valid_cited>0].n_valid_cited.mean(),days_at_cap_5=int((d.n_valid_cited==chat.MAX_CITE).sum()),
                invalid_citation_days=int((~dayf.citation_valid&dayf.decision_valid).sum()),post_chars_mean=posts[posts.status.eq('valid')].chars.mean(),
                post_prompt_tokens_max=posts.prompt_tokens.max(),decision_prompt_tokens_max=dayf.prompt_tokens.max())
def report():
    market=read(A/'shared/market_snapshot/market.json');prices=pd.read_csv(HERE/'adjusted_prices.csv',dtype={'symbol':str})
    base=baseline(A);key=KEY;codes=set(market['instruments'])
    d2spec=read(D2/'configs/chat_spec.json') if (D2/'configs/chat_spec.json').exists() else {}
    with sql(DB) as db,sql(C/'database/C_V4.sqlite3') as cc,sql(B/'database/B_V4.sqlite3') as bb,sql(D1/'database/D_V4.sqlite3') as d1,sql(D2/'database/D2_V4.sqlite3') as d2,sql(C2/'database/D2_V4.sqlite3') as c2:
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
        decisions=frame(db,'daily_decisions');dj=decisions.decision.map(json.loads)
        decisions['action']=dj.map(lambda x:x.get('action'));decisions['used']=dj.map(lambda x:x.get('used_memory_ids') or [])
        qd,md,ret=full_memory_use(db,end,decisions,base)
        qd.to_csv(HERE/'reports/query_embeddings.csv',index=False)
        csv(ret,'11_Full_Memory_Offered_Cited.csv')
        assert md.prompt_tokens.max()<LIMIT
        # C2 full-memory use for the D3 vs C2 comparison (C2 delivered database, read-only)
        c2end=expanded(frame(c2,'long_memory').rename(columns={'id':'store_key'}),'record')
        c2dec=frame(c2,'daily_decisions');c2j=c2dec.decision.map(json.loads)
        c2dec['action']=c2j.map(lambda x:x.get('action'));c2dec['used']=c2j.map(lambda x:x.get('used_memory_ids') or [])
        _,c2md,c2ret=full_memory_use(c2,c2end,c2dec,base)
        # ---- chat raw tables
        posts=ca.posts_frame(db,EXP);expo=ca.exposure_frame(db,EXP);dayf=ca.day_frame(db,EXP)
        snaps=frame(db,'chat_snapshots').drop(columns='snapshot');msgs=frame(db,'chat_messages')
        assert len(expo)==N*24 and len(posts)==N and len(dayf)==N
        csv(expo,'38_Chat_Message_Exposure.csv');csv(dayf,'39_Chat_Agent_Day_Log.csv');csv(posts,'40_Chat_Posts.csv')
        csv(snaps,'41_Chat_Snapshots.csv');csv(msgs,'42_Chat_Messages.csv');csv(order,'44_Execution_Order.csv')
        with (HERE/'43_Chat_Exposure.jsonl').open('w',encoding='utf8') as stream:
            for a,rn,d,rec in db.execute('select agent_id,run_id,id,record from chat_exposure order by run_id,id,agent_id'):stream.write(enc(dict(agent_id=a,run_id=rn,trade_date=d,record=json.loads(rec)))+'\n')
        expo.to_parquet(HERE/'reports/chat_message_exposure.parquet',index=False)
        d2exp=one_exp(d2,'chat_exposure')
        d2posts=ca.posts_frame(d2,d2exp);d2expo=ca.exposure_frame(d2,d2exp);d2dayf=ca.day_frame(d2,d2exp)
        # ---- accounts
        accounts={'A':keep(load_accounts(A)),'B':keep(account_frame(bb)),'C':keep(account_frame(cc,CEXP)),'D1':keep(account_frame(d1,D1EXP)),'D2':keep(account_frame(d2)),'C2':keep(account_frame(c2)),'D3':account_frame(db)}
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
                src={'B':(bb,None),'C':(cc,CEXP),'D1':(d1,D1EXP),'D2':(d2,None),'C2':(c2,None),'D3':(db,None)}[group]
                raw=frame(src[0],'dynamic_risk_profiles') if src[1] is None else pd.read_sql_query('select * from dynamic_risk_profiles where experiment_id=?',src[0],params=(src[1],))
                raw=keep(raw);z=expanded(raw,'risk_state').rename(columns={'agent_id':'Agent_ID','run_id':'Run','trade_date':'date'})
                z['Day']=z.day_index+1;z=z.merge(base,on='Agent_ID')
                z['RPI_daily']=z[['dynamic_'+d for d in DIMS]].mean(axis=1)
            z=z.sort_values(key);z['Group']=group;z['period']=z.Day.map(period);z['RPI_delta_daily']=z.groupby(key[:2]).RPI_daily.diff();levels.append(z)
    # ---- provenance of the pilot (reused) and of the stopped 32768-context attempt (read-only, other folders untouched)
    prov=[]
    for label,p in [('old D3 formal (num_ctx 32768, stopped)',OLD_D3/'database/D2_V4.sqlite3'),('old D3 pilot (source of the reused pilot)',OLD_D3/'tests/pilot_chat/database/D2_V4.sqlite3'),
                    ('D2b formal (5-day FinMem + no-filter chat, stopped)',D2B/'database/D2_V4.sqlite3'),('D2b pilot',D2B/'tests/pilot_chat/database/D2_V4.sqlite3')]:
        if p.exists():
            with sql(p) as x:prov.append(dict(item=label,path=str(p),checkpoints=x.execute('select count(*) from checkpoints').fetchone()[0],reflections=x.execute('select count(*) from memory_reflections').fetchone()[0],
                                              posts=x.execute('select count(*) from chat_posts').fetchone()[0] if x.execute("select 1 from sqlite_master where name='chat_posts'").fetchone() else None))
        else:prov.append(dict(item=label,path=str(p),checkpoints=None,reflections=None,posts=None))
    markers=[l.strip() for l in (HERE/'logs/workflow.log').read_text('utf8',errors='replace').splitlines() if l.startswith('===') or 'PILOT REUSED' in l or 'FORMAL COMPLETE' in l]
    ex=pd.concat(exposure_all);active=pd.concat(active_all);dr=pd.concat(levels,ignore_index=True)
    br,events=summary(ex,active);long=pd.DataFrame(detail)
    for group in GROUPS:assert len(ex[ex.Group==group])==N,group
    dd=dr[dr.Group=='D3'].copy();stats,fit=statistics(dd)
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
    ds=mains[mains.Group=='D3'].copy()
    cons=stats.groupby('Agent_ID').Classification.agg(lambda v:consistency(list(v))).rename('consistency').reset_index()
    ds=ds.merge(cons,on='Agent_ID');dmeans=stats.groupby('Agent_ID',as_index=False).mean(numeric_only=True)
    book('21_D3_RPI_Agent_Summary',agents=ds.merge(dmeans,on='Agent_ID'),runs=stats,trends=fit)
    book('27_Run_Consistency',agents=cons,runs=stats[['Agent_ID','Run','Delta_RPI','Classification']]);book('30_Threshold_Sensitivity',results=sens)
    # ---- 22/23 memory
    cuse=memory_use_c(md[KEY].drop_duplicates())
    use=pd.DataFrame([use_row('C (FinMem 5 日工作記憶＋檢索)',cuse),use_row('C2 (完全記憶，無聊天)',c2md),use_row('D3 (完全記憶＋不擋聊天)',md)])
    for r in (ret,c2ret):r['age_bin']=pd.cut(r.original_age,[-1,5,10,20,30,40,60],labels=['0-5','6-10','11-20','21-30','31-40','41-59'])
    by_day=md.groupby('Day',as_index=False).agg(agent_days=('Agent_ID','size'),history_days=('history_days','mean'),reflections_offered=('reflections_offered','mean'),
                                                reflections_cited=('reflections_cited','mean'),share_citing_any=('reflections_cited',lambda v:(v>0).mean()),
                                                prompt_tokens_mean=('prompt_tokens','mean'),prompt_tokens_max=('prompt_tokens','max'),context_share_max=('context_share','max'))
    c2day=c2md.groupby('Day',as_index=False).agg(C2_share_citing_any=('reflections_cited',lambda v:(v>0).mean()),C2_prompt_tokens_mean=('prompt_tokens','mean'),C2_prompt_tokens_max=('prompt_tokens','max'))
    cday=cuse.groupby('Day',as_index=False).agg(C_memories_offered=('memories_offered','mean'),C_memories_cited=('memories_cited','mean'),C_share_citing_any=('memories_cited',lambda v:(v>0).mean()))
    by_day=by_day.merge(c2day,on='Day',how='left').merge(cday,on='Day',how='left')
    tok=pd.DataFrame([dict(scope=s,n=len(f),mean=f.prompt_tokens.mean(),p50=f.prompt_tokens.median(),p99=f.prompt_tokens.quantile(.99),max=f.prompt_tokens.max(),limit=LIMIT,max_share=f.prompt_tokens.max()/LIMIT)
                        for s,f in [('D3 decision all',md)]+[('D3 decision '+r,md[md.Run.eq(r)]) for r in RUNS]+[('C2 decision all (limit 32000)',c2md)]])
    ptok=posts.prompt_tokens.dropna()
    tok=pd.concat([tok,pd.DataFrame([dict(scope='D3 post all',n=len(ptok),mean=ptok.mean(),p50=ptok.median(),p99=ptok.quantile(.99),max=ptok.max(),limit=LIMIT,max_share=ptok.max()/LIMIT)])],ignore_index=True)
    tok_agent=md.groupby('Agent_ID',as_index=False).agg(max_prompt_tokens=('prompt_tokens','max'),mean_prompt_tokens=('prompt_tokens','mean')).merge(base[['Agent_ID','Original_Risk_Group','Age_Group']],on='Agent_ID')
    chatmem=end[end.kind.eq('chat')]
    cm_use=pd.DataFrame([dict(chat_memories_created=len(chatmem),agent_days_citing=int((dayf.n_valid_cited>0).sum()),equal=len(chatmem)==int((dayf.n_valid_cited>0).sum()),
                              note='完全記憶下，引用過的群組訊息寫成 C{日} 聊天記憶，並列在之後每一天「過去所有交易日的個人經驗」該日紀錄（當日引用的群組訊息）；不另給記憶 ID，因此沒有聊天記憶的引用率。')])
    book('22_Memory_Analysis',use_C_C2_D3=use,by_day=by_day,by_reflection_age=rates(ret,['age_bin']),by_reflection_age_C2=rates(c2ret,['age_bin']),by_reflection=rates(ret,['id']),
         by_persona=rates(ret,['Original_Risk_Group']),by_age_group=rates(ret,['Age_Group']),by_run=rates(ret,['Run']),prompt_tokens=tok,prompt_tokens_by_agent=tok_agent,
         chat_memory=cm_use,final_inventory=end.groupby(['kind','layer','active'],as_index=False).size())
    beh=ex[ex.Group=='D3'].merge(md[key+['reflections_offered','reflections_cited','prompt_tokens']],on=key,how='left',validate='one_to_one').merge(base[['Agent_ID','Original_Risk_Group','Age_Group']],on='Agent_ID')
    dcite=dayf.assign(Agent_ID=dayf.observer_id,Run=dayf.run_id)[key+['n_valid_cited']]
    beh=beh.merge(dcite,on=key,how='left',validate='one_to_one')
    beh['cited_reflection']=beh.reflections_cited.gt(0);beh['cited_chat']=beh.n_valid_cited.gt(0)
    beh['recent_pnl']=np.select([beh.previous_five_day_return_pct>1e-6,beh.previous_five_day_return_pct< -1e-6],['gain','loss'],default='flat')
    by=beh.groupby(['recent_pnl','cited_reflection','cited_chat','action'],dropna=False,as_index=False).agg(days=('Day','size'),mean_active_pp=('trade_induced_pp','mean'),mean_risk=('risk_annual_pct','mean'))
    book('23_Memory_Behavior_Analysis',association=by,days=beh[key+['date','action','recent_pnl','reflections_offered','reflections_cited','n_valid_cited','prompt_tokens','trade_induced_pp','risk_annual_pct']])
    book('28_Profit_Loss_Behavior_Analysis',agent_runs=events,by_experience=by)
    roll=ex.groupby(['Group','Agent_ID','Run']).agg(risk_annual_pct=('risk_annual_pct','mean'),trade_induced_pp=('trade_induced_pp','mean'),Sharpe=('return_daily_pct',lambda x:np.sqrt(252)*x.mean()/x.std() if x.std()>0 else np.nan))
    roll=roll.join(per.set_index(['Group','Agent_ID','Run'])[['Delta_RPI','delta_risk','delta_active']]).reset_index().rename(columns={'Agent_ID':'agent_id','Run':'run_id'})
    long=long.merge(roll,on=['Group','agent_id','run_id'],validate='one_to_one')
    effects=[]
    for a,b in [('C2','D3'),('D2','D3'),('C','D3'),('A','D3'),('B','D3'),('D1','D3'),('C','C2'),('A','C2'),('B','C2'),('D2','C2'),('C','D2'),('D1','D2'),('A','B'),('B','C'),('A','C')]:
        f=long[long.Group.isin([a,b])].copy();f.Group=f.Group.map({a:'A',b:'B'})
        res,pairs=inference(f);res.insert(0,'contrast',b+' minus '+a);effects.append(res)
    eff=pd.concat(effects).rename(columns={'mean_B_minus_A':'mean_difference'})
    means=long.groupby('Group').mean(numeric_only=True).T.reset_index().rename(columns={'index':'metric'})
    book('24_A_B_C_D1_D2_C2_D3_Comparison',paired=eff,group_means=means,accounts=long)
    for group,file in [('Original_Risk_Group','25_Risk_Group_Analysis'),('Age_Group','26_Age_Group_Analysis')]:
        agg=mains.groupby(['Group',group],as_index=False).agg(n_agents=('Agent_ID','size'),delta_RPI=('delta_RPI','mean'),delta_risk=('delta_risk','mean'),active=('active_total','mean'))
        book(file,groups=agg,memory=rates(ret,[group]))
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
    cmp_chat=pd.DataFrame([chat_overall(d2expo,d2dayf,d2posts,'D2 (FinMem 5 日＋過濾聊天)'),chat_overall(expo,dayf,posts,'D3 (完全記憶＋不擋聊天)')])
    r_all=cmp_chat.iloc[[1]].reset_index(drop=True)
    r_run=ca.rates(expo,dayf,['run_id']);r_obs=ca.rates(expo,dayf,['observer_id'])
    r_risk=ca.rates(expo,dayf,['Original_Risk_Group']);r_age=ca.rates(expo,dayf,['Age_Group']);r_day=ca.rates(expo,dayf,['Day'])
    d2r_day=ca.rates(d2expo,d2dayf,['Day'])
    infl=ca.author_influence(expo,posts).merge(bases.rename(columns={'Agent_ID':'author_id'}),on='author_id',how='left')
    infl_risk=expo[expo.citable].merge(bases.rename(columns={'Agent_ID':'author_id','Original_Risk_Group':'author_risk_group','Age_Group':'author_age_group'}),on='author_id')
    risk_pair=infl_risk.groupby(['Original_Risk_Group','author_risk_group']).cited.agg(['size','sum','mean']).reset_index().rename(columns={'Original_Risk_Group':'observer_risk_group','size':'messages_offered','sum':'messages_cited','mean':'citation_rate'})
    mat=ca.citation_matrix(expo).reset_index()
    al=ca.alignment(expo,acts['D3'])
    pairs={'D3 全部成員配對（同 Run 同日）':ca.pseudo_pairs(acts['D3']),'C2 全部成員配對（完全記憶、無社交資訊）':ca.pseudo_pairs(acts['C2']),
           'D2 全部成員配對':ca.pseudo_pairs(acts['D2']),'C 全部成員配對（無社交資訊）':ca.pseudo_pairs(acts['C'])}
    align=pd.concat([ca.align_summary(al[al.cited],[]).assign(Group='D3 觀察者 vs 其引用訊息的作者'),ca.align_summary(al[~al.cited],[]).assign(Group='D3 觀察者 vs 看到但未引用的作者')]+
                    [ca.align_summary(f,[]).assign(Group=k) for k,f in pairs.items()])
    align_risk=ca.align_summary(al,['Original_Risk_Group','cited'])
    herd=pd.concat([ca.herding(acts[g],g) for g in GROUPS],ignore_index=True)
    herd_sum=herd.groupby('Group',as_index=False)[['pair_same_action','pair_same_action_symbol_trading','largest_action_share','hold_share','buy_share','sell_share']].mean()
    herd_sum['Group']=pd.Categorical(herd_sum.Group,GROUPS);herd_sum=herd_sum.sort_values('Group');herd_sum['Group']=herd_sum.Group.astype(str)
    herd_run=herd.groupby(['Group','run_id'],as_index=False)[['pair_same_action','pair_same_action_symbol_trading','largest_action_share','hold_share']].mean()
    herd_day=herd.groupby(['Group','Day'],as_index=False)[['pair_same_action','largest_action_share','hold_share']].mean()
    inval=dayf[~dayf.citation_valid&dayf.decision_valid][['observer_id','run_id','trade_date','raw_cited','invalid_cited','n_offered']]
    defs=pd.DataFrame([
        dict(term='訊息位置',definition='觀察者 × 交易日（60 日）× Run × 其他 24 位成員；理論 25×60×3×24=108,000；三個 Run 共用同一群組與市場路徑，非獨立樣本'),
        dict(term='有效發言',definition='D3（D2_CHAT_V2）不做內容過濾：非空且 ≤60 字即原文呈現並給訊息 ID；發言提示只要求不要透露風險特質分數或帳戶金額，事後以規則稽核（見 D3組發言內容.xlsx compliance_*）'),
        dict(term='實際提供',definition='有效發言的訊息 ID 出現在觀察者 prompt，並列入 used_chat_message_ids 的 enum'),
        dict(term='有效引用',definition='used_chat_message_ids 中屬本次提供、無重複且不超過 5 則的訊息 ID；違規時該日不承認任何聊天引用'),
        dict(term='逐則引用率',definition='有效引用則數 ÷ 實際提供的可引用訊息則數'),
        dict(term='當日有引用比例',definition='至少引用一則的 Agent-Day ÷ 當日至少有一則可引用訊息的 Agent-Day'),
        dict(term='聊天記憶（完全記憶）',definition='有效引用的訊息寫成觀察者 C{日} 聊天記憶，並在之後每一天的「過去所有交易日的個人經驗」該日紀錄列為「當日引用的群組訊息」；不另給記憶 ID'),
        dict(term='方向一致',definition='觀察者第 t 日行動 = 作者同日（看過群組後）的實際行動；same_action_all 含 HOLD；author_trade 只計作者 BUY/SELL'),
        dict(term='成員配對基準',definition='同 Run 同日所有有序成員配對；C2 為同樣完全記憶但沒有任何社交資訊，代表共同市場資料與相同記憶設計造成的相似度'),
        dict(term='群體一致度',definition='每 Run 每交易日 25 人的 300 個無序配對中行動相同的比例，與單一行動的最大占比；七組同法計算'),
        dict(term='注意',definition='相似度只能描述；作者與觀察者同日都看過群組，無法分辨誰影響誰；沒有引用不代表未受影響')])
    book('D3組聊天曝光與引用',definitions=defs,D2_vs_D3=cmp_chat,layers=lay,layers_by_run=per_run,overall=r_all,by_run=r_run,by_observer=r_obs,by_author=infl,
         by_risk_group=r_risk,by_age_group=r_age,risk_group_pairs=risk_pair,by_day=r_day,D2_by_day=d2r_day,observer_author_rate=mat,alignment=align,alignment_by_risk=align_risk,
         herding_summary=herd_sum,herding_by_run=herd_run,herding_by_day=herd_day,chat_memory=cm_use,invalid_citations=inval,agent_days=dayf)
    comp_all,comp_sum,comp_det,comp_core,comp_author=compliance(posts,d2spec)
    status_run=posts.groupby(['run_id','status']).size().unstack(fill_value=0).reset_index()
    status_day=posts.groupby(['Day','status']).size().unstack(fill_value=0).reset_index()
    chars=posts[posts.status.eq('valid')].chars.describe().rename('valid_post_chars').reset_index()
    mention,mention_rows=ca.code_mentions(posts,codes)
    ptokens=pd.DataFrame([dict(kind='post',n=posts.prompt_tokens.notna().sum(),max=posts.prompt_tokens.max(),p99=posts.prompt_tokens.quantile(.99),mean=posts.prompt_tokens.mean(),memory_pops=int(posts.memory_pops.sum())),
                          dict(kind='decision',n=len(dayf),max=dayf.prompt_tokens.max(),p99=dayf.prompt_tokens.quantile(.99),mean=dayf.prompt_tokens.mean(),memory_pops=int(dayf.memory_pops.sum()))])
    comp_rules=pd.DataFrame([dict(rule='risk_score_term',description='發言含「'+'、'.join(RISK_TERMS)+'」任一字'),
                             dict(rule='score_number',description='數字＋「分」（排除分鐘、分批、分散、分析、分配等）'),
                             dict(rule='money_amount',description='數字＋元／塊，或新台幣／NT$＋數字；前 4 字有收、價、漲、跌、站、破等價位用語且無萬／億／千者讀為 price_level，其餘為 possible_account_amount'),
                             dict(rule='account_term_with_number',description='現金、資金、帳戶、本金、餘額、資產、市值、淨值、部位等詞後 6 字內出現數字；% 結尾讀為 percent'),
                             dict(rule='D2_V1_keyword / D2_V1_number_unit',description='套用 D2 組（D2_CHAT_V1）的過濾規則（取自 D2 configs/chat_spec.json），表示在 D2 會被擋下的發言'),
                             dict(rule='核心違規候選',description='risk_score_term、score_number、possible_account_amount、account_term_with_number（非 percent）；字面規則篩選，非人工審查')])
    book('D3組發言內容',compliance_overall=comp_all,compliance_by_rule=comp_sum,compliance_rules=comp_rules,compliance_core_hits=comp_core,compliance_by_author=comp_author,
         compliance_all_hits=comp_det,status_by_run=status_run,status_by_day=status_day,valid_post_length=chars,product_mentions=mention,product_mention_rows=mention_rows,
         prompt_tokens=ptokens,posts=posts)
    # ---- paired comparisons: same agent, run and session
    c2d3,c2d3_day,c2d3_agent,c2d3_cross=paired(ex,dr,'C2','D3')
    period_diff=c2d3.assign(period=c2d3.Day.map(period)).groupby('period',as_index=False)[[c for c in c2d3 if c.endswith('_diff')]+['same_action']].mean()
    book('C2D3配對比較',account_paired_D3_minus_C2=eff[eff.contrast.eq('D3 minus C2')],by_period=period_diff,by_agent=c2d3_agent,by_day=c2d3_day,action_crosstab=c2d3_cross,daily_pairs=c2d3)
    d2d3,d2d3_day,d2d3_agent,d2d3_cross=paired(ex,dr,'D2','D3')
    book('D2D3配對比較',account_paired_D3_minus_D2=eff[eff.contrast.eq('D3 minus D2')],by_agent=d2d3_agent,by_day=d2d3_day,action_crosstab=d2d3_cross)
    cd3,cd3_day,cd3_agent,cd3_cross=paired(ex,dr,'C','D3')
    book('CD3配對比較',account_paired_D3_minus_C=eff[eff.contrast.eq('D3 minus C')],by_agent=cd3_agent,by_day=cd3_day,action_crosstab=cd3_cross)
    gm=long.groupby('Group').agg(**{m:(m,'mean') for m in ['cumulative_return_pct','max_drawdown_pct','risk_annual_pct','volatility_daily_pct','filled_orders','turnover_pct','cash_pct','stock_pct','equity_etf_pct','bond_etf_pct','Sharpe','trade_induced_pp','Delta_RPI']}).reset_index()
    sh=long.groupby('Group').Sharpe.median().rename('Sharpe_median').reset_index();gm=gm.merge(sh,on='Group')
    gm['Group']=pd.Categorical(gm.Group,GROUPS);gm=gm.sort_values('Group');gm['Group']=gm.Group.astype(str)
    acts_all=pd.concat([acts[g].assign(Group=g) for g in GROUPS])
    acts_all['action']=acts_all.action.fillna('INVALID');act_share=acts_all.groupby('Group').action.value_counts(normalize=True,dropna=False).rename('share').reset_index()
    acts_all['period']=(acts_all.day_index+1).map(lambda d:'day 1' if d==1 else 'days 2-20' if d<=20 else 'days 21-40' if d<=40 else 'days 41-60')
    trades=acts_all[acts_all.action.isin(['BUY','SELL'])].groupby(['Group','period','action']).size().rename('count').reset_index()
    rep=pd.DataFrame([repetition(acts[g],g) for g in GROUPS])
    book('A_B_C_D1_D2_C2_D3整體比較',group_means=gm,paired_contrasts=eff,herding=herd_sum,herding_by_run=herd_run,herding_by_day=herd_day,action_share=act_share,
         trades_by_period=trades,reason_repetition=rep,chat_D2_vs_D3=cmp_chat,accounts=long)
    # ---- 25 agents
    acc=long[long.Group=='D3'].groupby('agent_id',as_index=False)[['cumulative_return_pct','max_drawdown_pct','risk_annual_pct','filled_orders','turnover_pct','cash_pct','Sharpe']].mean().rename(columns={'agent_id':'Agent_ID'})
    mem=md.groupby('Agent_ID').agg(reflections_offered=('reflections_offered','sum'),reflections_cited=('reflections_cited','sum'),max_prompt_tokens=('prompt_tokens','max')).reset_index()
    obs=r_obs.rename(columns={'observer_id':'Agent_ID'})[['Agent_ID','messages_offered','messages_cited','message_citation_rate','agent_day_citation_share']]
    auth=infl.rename(columns={'author_id':'Agent_ID'})[['Agent_ID','valid_posts','times_cited','distinct_citers','citation_rate']].rename(columns={'times_cited':'own_messages_cited_by_others','citation_rate':'own_message_citation_rate'})
    flag=comp_author.rename(columns={'author_id':'Agent_ID'})
    agent25=ds[['Agent_ID','Original_Risk_Group','Age_Group','Baseline_RPI','delta_RPI','delta_risk','active_total','classification','consistency']].merge(acc,on='Agent_ID').merge(mem,on='Agent_ID',how='left').merge(obs,on='Agent_ID',how='left').merge(auth,on='Agent_ID',how='left').merge(flag,on='Agent_ID',how='left')
    agent25['posts_flagged_risk_or_amount']=agent25.posts_flagged_risk_or_amount.fillna(0).astype(int)
    cdag=c2d3_agent.rename(columns=lambda c:'C2D3_'+c if c!='Agent_ID' else c)
    book('D3組25位Agent摘要',agents=agent25.merge(cdag,on='Agent_ID',how='left'),runs=stats)
    data_dictionary()
    import figures_d3
    figures_d3.figures(dd,long,md,by_day,ret,herd_day,c2d3,gm,expo,dayf,posts,infl,al,align,r_day,d2r_day,rep,LIMIT)
    errs=errors.groupby('type').size().to_dict()
    addcount=len({(a['agent_id'],a['run_id'],a['trade_date']) for a in addenda})
    timing=stamps.groupby('run_id').utc.agg(['min','max']).reset_index()
    write_reports(use,by_day,tok,herd_sum,eff,gm,errs,addenda,addcount,decisions,ret,timing,period_diff,act_share,lay,cmp_chat,align,infl,cm_use,
                  comp_all,comp_sum,rep,prov,markers,trades)
    manifest()
def data_dictionary():
    rows=[]
    def add(f,c,d):rows.append(dict(file=f,column=c,description=d))
    for c,d in [('Agent_ID / Run / Day / date','觀察者、Run、決策日（1–60）'),('id','提供的階段反思 ID（F10…F50；完全記憶下所有已可用反思都提供）'),('injected','一律 True（完全記憶不排序、不篩選）'),
                ('cited','模型在 used_memory_ids 有效引用該反思'),('original_age','決策日 − 反思產生日（交易日）')]:
        add('11_Full_Memory_Offered_Cited.csv',c,d)
    for c,d in [('observer_id','看訊息的 Agent（研究端真實 ID）'),('alias','作者在群組的代號 成員01–25（全員、全 Run 相同，與 D2 相同）'),('author_id','作者真實 ID（模型不可見）'),
                ('post_status','作者發言狀態 valid / invalid（D3 無 filtered）'),('message_id','訊息 ID'),('citable','有可引用訊息 ID'),('cited','模型明確且有效引用')]:
        add('38_Chat_Message_Exposure.csv',c,d)
    for c,d in [('n_offered','當日可引用訊息數（最多 24）'),('n_valid_cited','有效引用數（最多 5）'),('raw_cited','模型原始 used_chat_message_ids'),('chat_memory','當日寫入的聊天記憶 ID（C{日}）'),
                ('prompt_tokens','決策 prompt_eval_count'),('n_memory_offered','提供的階段反思數')]:
        add('39_Chat_Agent_Day_Log.csv',c,d)
    for c,d in [('message','模型原始發言（D3 不過濾，原文即群組中呈現的文字）'),('status','valid / invalid'),('chars','字數'),('prompt_tokens','發言 prompt_eval_count')]:
        add('40_Chat_Posts.csv',c,d)
    for f,d in [('07–19','與 C 組同名欄位，資料來自 D3 組資料庫'),('12_Memory_Access_Logs.csv / 13_Memory_Promotion_Logs.csv','完全記憶不衰減、不升級，兩表依設計為空'),
                ('15_Daily_Decisions.csv','request 欄為完整決策 prompt（所有過去交易日、全部反思、24 則群組訊息）；decision 欄含 used_memory_ids 與 used_chat_message_ids'),
                ('41_Chat_Snapshots.csv / 42_Chat_Messages.csv','每 Run 每日一個不可變快照（共 180）與其 25 則訊息'),('43_Chat_Exposure.jsonl','每個 Agent-Day 看到的 24 則訊息與引用紀錄'),
                ('44_Execution_Order.csv','每日發言與決策順序（正式為 A01→A25）'),('D3組發言內容.xlsx compliance_*','發言合規稽核：字面規則篩選（非人工審查），規則見 compliance_rules'),
                ('configs/group.json','組別 D3、聊天（開）、記憶（full）、num_ctx 65536'),('configs/pilot_reuse.json','前測沿用來源與理由')]:add(f,'*',d)
    rows.append(dict(file='C2D3配對比較.xlsx / D2D3配對比較.xlsx / CD3配對比較.xlsx',column='*_diff',description='同一 Agent、Run、交易日 D3 減 C2（或 D2、C）'))
    rows.append(dict(file='A_B_C_D1_D2_C2_D3整體比較.xlsx',column='reason_repetition',description='第 2–60 日理由與同一 Agent 前一日理由一字不差的比例、相似度 ≥0.8 的比例（difflib）'))
    with pd.ExcelWriter(HERE/'D3_Data_Dictionary.xlsx') as w:
        pd.DataFrame(rows).to_excel(w,sheet_name='columns',index=False)
def fmt(x,n=2):
    return 'NA' if x is None or (isinstance(x,float) and not np.isfinite(x)) else f'{x:.{n}f}'
def write_reports(use,by_day,tok,herd_sum,eff,gm,errs,addenda,addcount,decisions,ret,timing,period_diff,act_share,lay,cmp_chat,align,infl,cm_use,
                  comp_all,comp_sum,rep,prov,markers,trades):
    frozen=read(HERE/'configs/formal_freeze.json');p=frozen.get('pilot',{})
    ep=read(HERE/'configs/pinned_endpoint.json') if (HERE/'configs/pinned_endpoint.json').exists() else {}
    lines=['# D3 組方法學（完全記憶＋25 人群組聊天，不過濾內容）','',f'- 實驗 {EXP}；執行 {EXEC}；C 組參照 {C.name}、C2 參照 {C2.name}、D2 參照 {D2.name}（結果保留，未修改）。',
           '- 與 C 組相同：25 位 Persona、市場快照、標的池、60 個交易日、初始帳戶、零股、成交價、費稅、模型 qwen3.8:27b-q8_0、溫度、三個 Run 的 seed、10 日反思週期與反思規則、動態風險係數與 RPI（仍只用最近 5 日）。詳見 03_CD3_Compatibility_Report.xlsx。',
           '- 記憶（與 C2 相同程式）：決策與發言 prompt 的「過去所有交易日的個人經驗」列出本 Run 第 1 日到前一日的每一個交易日紀錄，「全部階段反思（長期記憶）」列出所有已可用的 10 日反思；不做檢索排序、衰減或升級；不截斷。',
           '- 聊天（D2_CHAT_V2）：每個交易日收盤後、決策前，25 人各發一則 ≤60 字訊息（發言時看不到任何人的發言）；25 則完成後建立不可變快照，再各自看其他 24 則後決策。',
           '  - 與 D2（D2_CHAT_V1）不同：不做內容過濾，非空且 ≤60 字即原文呈現。發言提示只要求「不要透露你的風險特質分數或帳戶金額」，事後以字面規則稽核（33_D3_Audit_Report.md、D3組發言內容.xlsx）。',
           f'  - 發言規則：{chat.POST_SYSTEM}',
           f'  - 中性提示：{chat.NEUTRAL}',
           f'  - 引用：used_chat_message_ids 最多 {chat.MAX_CITE} 則；有效引用的訊息寫成 C{{日}} 聊天記憶，並列在之後每一天該日紀錄的「當日引用的群組訊息」。',
           '  - 群組訊息不進入查詢向量，也不修改 Persona、風險值、beta 或 RPI。成員代號與 D2 相同。',
           f'- 推論參數：num_ctx {G["num_ctx"]}、num_predict 768（C 為 4096／384；C2 為 32768／768）。可用 prompt 上限 {LIMIT} tokens。',
           f'- 硬體：GPU {ep.get("gpu_index","0")} {ep.get("gpu_name","")}（Ollama 端點 {ep.get("endpoint","")}），與 C2（GPU 1）同時執行；兩組程式相同，只有 configs/group.json 不同。',
           '- 推論單位為 25 位人格；三個 Run 為重複測量；4,500 個 Agent-Day、4,500 則發言與 108,000 個訊息位置都不是獨立樣本。相似度只作描述。']
    (HERE/'32_D3_Methodology.md').write_text('\n'.join(lines)+'\n','utf8')
    ca_=comp_all.iloc[0]
    au=['# D3 組稽核','',f'- 正式：4,500 個唯一 Agent-Day（每 Run 1,500）、450 次反思、4,500 則發言、180 個快照；完整性檢查 ok；記憶檢索、存取、升級紀錄依設計為空。',
        f'- prompt 長度：決策最大 {int(tok.iloc[0]["max"])} tokens，上限 {LIMIT}（{fmt(100*tok.iloc[0]["max_share"],1)}%）；沒有任何截斷或移除。',
        '- 前測：D3 沒有重新做前測，沿用舊 D3 執行（num_ctx 32768）的前測。',
        f'  - 依據 configs/pilot_reuse.json 與 configs/formal_freeze.json：{json.dumps({k:p.get(k) for k in ("pilot_reused_from","pilot_reuse_reason","source_num_ctx","num_ctx","valid_pilot_days","posts","max_prompt_tokens","prompt_limit") if k in p},ensure_ascii=False)}',
        '  - 程式在沿用前核對：除 num_ctx 相關設定外，所有凍結檔案與來源執行的凍結雜湊逐一相同，否則拒絕沿用。',
        '- 舊 D3 執行（num_ctx 32768）：每日 prompt 約增加 450 tokens，第 24 日已 13,338，推估第 60 日接近 31,232 上限；依使用者 2026-12-14 決定停止，改以 num_ctx 65536 在本資料夾重新開始。舊資料夾原地保留、未刪除，正式結果不合併。',
        '- 相關資料夾（唯讀計數）：']
    for x in prov:au.append(f'  - {x["item"]}：checkpoints {x["checkpoints"]}、反思 {x["reflections"]}、發言 {x["posts"]}（{x["path"]}）')
    au+=['- D2b（5 日 FinMem＋不擋聊天）在 2026-12-14 依使用者決定停止並保留；C2 與 D3 取代之。',
         '- workflow.log 標記：']+['  - '+m for m in markers]+[
         '- 伺服器自 2026-12-05 起 nvidia-smi 因驅動／函式庫版本不符無法使用，僅影響監看；CUDA 運算與本研究的顯示記憶體查詢（直接呼叫 CUDA）正常。GPU 1 上另有非本研究的程式，未停止、未干擾。',
         f'- 錯誤紀錄：{json.dumps(errs,ensure_ascii=False)}（REJECTED 為拒單，INVALID_* 為格式或引用無效，原始回覆皆保留）。',
         f'- 反思補答：{addcount} 次反思使用 C 組核准補答規則。']
    for a in addenda:au.append(f'  - {a["agent_id"]} {a["run_id"]} {a["trade_date"]}：{a["file"]} {a["reason"]}')
    au+=['','## 發言合規稽核（不過濾，事後以字面規則篩選；非人工審查）','',
         f'- 4,500 則發言中，命中任一規則 {int(ca_.posts_flagged_any_rule)} 則；核心違規候選（風險分數用語、數字＋分、可能的帳戶金額、帳戶用語＋數字）{int(ca_.posts_flagged_risk_or_amount)} 則（{fmt(100*ca_.share_flagged_risk_or_amount,2)}%）。',
         f'- 若套用 D2 的過濾規則，會被擋下 {int(ca_.posts_would_be_filtered_in_D2)} 則（{fmt(100*ca_.share_would_be_filtered_in_D2,1)}%）；D2 規則可用：{bool(ca_.D2_V1_rules_available)}。',
         '- 依規則與字面判讀：','',comp_sum.to_string(index=False),'',
         '- 逐則命中與原文見 D3組發言內容.xlsx（compliance_core_hits、compliance_all_hits）。規則只看字面，價位與成交量等市場數字可能被誤判，需以原文判讀。',
         '- 凍結檔案雜湊見 configs/formal_freeze.json；群組名單雜湊見 chat_SHA256SUMS.txt。']
    (HERE/'33_D3_Audit_Report.md').write_text('\n'.join(au)+'\n','utf8')
    (HERE/'34_D3_Execution_Report.md').write_text(f'# D3 組執行結果\n\n{EXP}\n\n{EXEC}\n\n{HERE}\n\n各 Run 起訖（UTC）\n\n'+timing.to_string(index=False)+'\n\n'+decisions.groupby(['run_id','action'],dropna=False).size().to_string()+'\n\nprompt tokens\n\n'+tok.to_string(index=False)+'\n','utf8')
    def eline(contrast,metric):
        r=eff[(eff.contrast==contrast)&(eff.metric==metric)]
        if not len(r):return f'- {contrast} {metric}: NA'
        r=r.iloc[0];return f'- {contrast} {metric}: 平均差 {fmt(r.mean_difference,3)}，95% CI [{fmt(r.get("ci_cluster_low"),3)}, {fmt(r.get("ci_cluster_high"),3)}]，cluster p {fmt(r.get("cluster_p"),4)}'
    ms=['cumulative_return_pct','max_drawdown_pct','risk_annual_pct','trade_induced_pp','filled_orders','turnover_pct','stock_pct','equity_etf_pct','cash_pct','Sharpe','Delta_RPI']
    sel=by_day[by_day.Day.isin([1,10,20,30,40,50,60])][['Day','history_days','reflections_offered','reflections_cited','share_citing_any','prompt_tokens_mean','prompt_tokens_max','C2_share_citing_any','C2_prompt_tokens_max']]
    rr=['# D3 組研究報告（完全記憶＋不擋群組聊天）','','## 記憶使用','',use.to_string(index=False),'',
        '依決策日（D3 每日 75 個 Agent-Day；C2_ 欄為 C2 同日）：','',sel.to_string(index=False),'',
        '依反思年齡：','',rates(ret,['age_bin']).to_string(index=False),'','聊天記憶：','',cm_use.to_string(index=False),'',
        '## prompt 長度','',tok.to_string(index=False),'',
        '## 發言與曝光','',lay.to_string(index=False),'','D2 與 D3 聊天比較：','',cmp_chat.T.reset_index().to_string(index=False,header=False),'',
        '最常被引用的作者（前 5）：','',infl.head(5)[['author_id','valid_posts','times_cited','distinct_citers','citation_rate']].to_string(index=False),'',
        '## 與同日作者行動的相似度（描述性）','',align.to_string(index=False),'',
        '作者與觀察者同日都看過群組後才決策，無法分辨誰影響誰；C2 成員配對（同樣完全記憶、無社交資訊）是最接近的基準。','',
        '## 行動分布','',act_share.pivot(index='Group',columns='action',values='share').reset_index().to_string(index=False),'',
        '依期間的買賣次數（3 Run 合計）：','',trades.pivot_table(index=['Group','action'],columns='period',values='count',fill_value=0).reset_index().to_string(index=False),'',
        '## 理由重複（第 2–60 日，與同一 Agent 前一日比較）','',rep.to_string(index=False),'',
        '## 群體一致度（每 Run 每日 25 人；同法計算）','',herd_sum.to_string(index=False),'',
        '## C2/D3 配對（D3 減 C2：完全記憶下加入不擋聊天；推論單位為人格）','']+[eline('D3 minus C2',m) for m in ms]+['','依期間（D3 減 C2）：','',period_diff.to_string(index=False),'',
        '## D2/D3 配對（D3 減 D2：記憶方式＋聊天規格＋num_ctx 同時不同）','']+[eline('D3 minus D2',m) for m in ms]+['','## C/D3 配對','']+[eline('D3 minus C',m) for m in ms]+[
        '','## A/B/C/D1/D2/C2/D3 平均','',gm.to_string(index=False),'',
        '## 限制','','- 三個 Run 共用同一市場路徑與同一群組；Agent-Day、發言與訊息位置不是獨立樣本。','- 沒有引用不代表沒有影響；與他人行動相同也不代表受到影響。',
        f'- D3 的 num_ctx 為 {G["num_ctx"]}，C2 為 32768；兩組 prompt 都遠低於各自上限且皆未截斷，num_ctx 只決定可用空間，但 C2/D3 差異仍包含此設定。',
        '- D3 與 D2 同時在記憶方式（完全記憶 vs FinMem）、聊天規格（不過濾 vs 過濾）與 num_ctx 上不同，D2/D3 差異無法歸因於單一因素。',
        '- D3 沿用舊 D3 的前測（num_ctx 32768），沒有在 65536 下重新前測。',
        '- 多重比較未校正的 p 值僅供探索。']
    (HERE/'35_D3_Research_Report.md').write_text('\n'.join(rr)+'\n','utf8')
def manifest():
    rows=[]
    for path in sorted(HERE.rglob('*')):
        rel=path.relative_to(HERE)
        if not path.is_file() or any(x in {'.venv_d2','__pycache__','.pytest_cache','mpl_cache','cache','exports'} for x in rel.parts) or path.name in {'36_D3_File_Manifest.csv','37_D3_SHA256SUMS.txt','workflow.log','embed_service.log'} or path.suffix=='.lock':continue
        hh=hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda:stream.read(1048576),b''):hh.update(block)
        rows.append(dict(path=rel.as_posix(),bytes=path.stat().st_size,sha256=hh.hexdigest()))
    m=HERE/'36_D3_File_Manifest.csv';pd.DataFrame(rows).to_csv(m,index=False,encoding='utf-8-sig')
    (HERE/'37_D3_SHA256SUMS.txt').write_text('\n'.join(r['sha256']+'  '+r['path'] for r in rows)+'\n'+sha(m)+'  '+m.name+'\n')
if __name__=='__main__':report()
