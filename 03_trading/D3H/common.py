from preflight import *
import copy,statistics,json
from decimal import Decimal as D
from analyze_risk_exposure import weights,alloc,change
DAILY={'daily_decisions':'decision_date text,fill_date text,decision text,request text,response_raw text','transactions':'order_id text,transaction_id text,execution text','portfolio_daily':'state text,valuation text','dynamic_risk_profiles':'risk_state text','daily_rpi':'baseline_rpi real,current_rpi real,previous_rpi real,delta_baseline real,delta_daily real','memory_events':'event text','memory_window_daily':'event_ids text,context text','portfolio_risk_exposure':'risk_annual_pct real,exposure text','trade_induced_risk_change':'change_pp real,details text','checkpoints':'utc text'}
COLS='experiment_id,execution_id,agent_id,run_id,trade_date,day_index'
def profile(p,beta,events,prev):
    if len(events)>5:raise ValueError('Window exceeds five sessions')
    v=None
    for e in events:
        start,end=D(e['equity_before']),D(e['equity_after'])
        if min(start,end)<=0 or v is not None and start!=v:raise ValueError('Invalid portfolio path')
        v=end
    raw=float(100*(v/D(events[0]['equity_before'])-1)) if events else 0.
    effective=min(5.,max(-5.,raw))
    base=p[RISK];now=base.copy()
    risk={'raw_return_5d':raw,'effective_return_5d':effective,'window_days':len(events)}
    for k,zh in DIMS.items():
        value=base[zh]+beta[k]*effective
        now[zh]=min(5.,max(1.,value))
        risk.update({f'baseline_{k}':base[zh],f'dynamic_{k}':now[zh],f'delta_{k}':now[zh]-base[zh],f'beta_{k}':beta[k],f'boundary_{k}':now[zh] in (1,5),f'clipped_{k}':value!=now[zh]})
    b=statistics.mean(base[k] for k in DIMS.values());r=statistics.mean(now[k] for k in DIMS.values())
    return now,risk,(b,r,prev,r-b,None if prev is None else r-prev)
def request(orig,p,now,events,aid,run,day):
    req=copy.deepcopy(orig);obs=json.loads(req['messages'][1]['content'])
    assert obs['人格']==p and obs['決策日']==day
    if not all(e['agent_id']==aid and e['run_id']==run and e['execution_id']==EXEC and e['fill_date']<=day and e['decision_date']<day for e in events):raise ValueError('Memory isolation or availability violation')
    memory=[{k:e[k] for k in ('decision_date','fill_date','action','symbol','quantity','reason','status','execution_price','filled_shares','commission','tax','realized_pnl','unrealized_pnl','daily_return_pct','equity_change')} for e in events]
    obs['人格'][RISK]={k:(round(v,4) if k in DIMS.values() else v) for k,v in now.items()}
    obs['最近五個交易日的個人經驗']=memory
    req['messages'][0]['content']+='目前有效的風險控制值代表當下投資偏好與狀態。請依財務背景、流動性、近期經驗與市場資訊自主決策。控制值不規定買賣方向或配置比例。'
    req['messages'][1]['content']=enc(obs)
    return req,memory
def register(db,ident,people,runs):
    key='experiment_id text not null,execution_id text not null,agent_id text not null,run_id text not null,trade_date text not null,day_index integer not null'
    with db:
        for name,cols in DAILY.items():
            db.execute(f'create table if not exists {name}({key},{cols},primary key(experiment_id,execution_id,agent_id,run_id,trade_date), unique(experiment_id,execution_id,agent_id,run_id,day_index))')
        db.execute('create view if not exists dynamic_risk_states as select * from dynamic_risk_profiles')
        db.execute(f'create table if not exists error_logs({key},type text,detail text)')
        for tabname,keys,vals in [('experiment_config','experiment_id,execution_id','config'),('experiment_agents','experiment_id,execution_id,agent_id','profile'),('baseline_risk_profiles','experiment_id,execution_id,agent_id','baseline'),('simulation_runs','experiment_id,execution_id,run_id','seed')]:
            columns=keys.split(',')+[vals]
            db.execute(f"create table if not exists {tabname}("+','.join(c+' text not null' for c in columns)+f',primary key({keys}))')
        db.execute('insert or ignore into experiment_config values(?,?,?)',(ident,EXEC,enc(read(HERE/'01_D2_V4_Experiment_Config.json'))))
        for aid,p in people.items():
            db.execute('insert or ignore into experiment_agents values(?,?,?,?)',(ident,EXEC,aid,enc(p['agent_input'])))
            db.execute('insert or ignore into baseline_risk_profiles values(?,?,?,?)',(ident,EXEC,aid,enc(p['agent_input'][RISK])))
        for r,s in runs:db.execute('insert or ignore into simulation_runs values(?,?,?,?)',(ident,EXEC,r,str(s)))
def exposure(model,m,day,fill,state,ex,val,dec,previous):
    pos=state['positions'].copy();cash=float(val['cash']);receiv=float(val['receivables_value']);bar=m['bars'][fill]
    pre=pos.copy();before=cash
    if ex['status']=='FILLED':
        s=dec['symbol'];sign={'BUY':1,'SELL':-1}[dec['action']]
        pre[s]=pre.get(s,0)-sign*ex['filled_shares']
        if not pre[s]:del pre[s]
        before+=sign*float(ex['gross'])+float(ex['commission'])+float(ex['tax'])
    wb,eb=weights(pre,bar,'open_price',before,receiv);wa,ea=weights(pos,bar,'open_price',cash,receiv)
    wc,ec=weights(pos,bar,'close_price',cash,receiv)
    assert abs(ec-float(val['equity']))<1e-5
    rb,ra,rc=map(float,(model.risk(wb,day),model.risk(wa,day),model.risk(wc,fill)))
    delta=float(change(wb,wa,rb,ra))
    import math
    def clean(v):return v if math.isfinite(v) else None
    return (clean(rc),{'weights_close':wc,**alloc(wc,m['instruments'],cash,ec),'cov_through':fill,'passive_residual_pp':None if previous is None else clean(rc-previous-delta)}),(clean(delta),{'weights_before':wb,'weights_after':wa,'risk_before':clean(rb),'risk_after':clean(ra),'cov_through':day,'common_price_date':fill,'reference':'open'})
