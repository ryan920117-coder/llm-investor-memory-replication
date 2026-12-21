from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
import math, time, uuid
from market_v2 import *

P=PG+'.'
S=engine.base
SYMBOL={'anyOf':[{'type':'string','enum':CODES},{'type':'null'}]}
FIELDS={'action':{'type':'string','enum':['BUY','SELL','HOLD']},'symbol':SYMBOL,'quantity':{'type':'integer','minimum':0,'maximum':10000},
        'reason':{'type':'string','minLength':1,'maxLength':300},'confidence':{'type':'number','minimum':0,'maximum':1}}
SCHEMA={'type':'object','properties':FIELDS,'required':list(FIELDS),'additionalProperties':False}
def now():return datetime.now(timezone.utc).isoformat()
def initial(p):
    return {**S.initial({'initial_cash':p['initial_cash']}),'cost':{},'realized':'0','dividends_earned':'0'}
def make_request(p,state,m,i,seed):
    d=m['days'][i]
    quotes=[]
    for c in CODES:
        b=m['bars'][d][c]
        quotes.append([c,engine.LABEL[m['instruments'][c]],*[b[k] for k in ('open_price','high_price','low_price','close_price','volume')]])
    obs={'人格':p['agent_input'],'決策日':d,'現金（元）':state['cash'],'目前持股':state['positions'],'各持股總成本含買進手續費（元）':state['cost'],
         '應收配息合計（元）':str(sum((D(x['amount']) for x in state['receivables'].values()),D(0))),
         '共同商品池與當日行情（代號、種類、開、高、低、收、成交量千股）':quotes}
    system=('你在做歷史投資模擬。依單一人格和當日收盤後資訊，自主選擇下一交易日一筆 BUY、SELL 或 HOLD。背景所列資產配置屬人物背景，模擬帳戶的現金與持股以當日帳戶為準。'
            '金額為新臺幣，風險特質各自 1 至 5 分，數值越高代表對該項描述程度越高。可不交易。只准現金及現有持股，禁止融資、放空。'
            '交易限商品池內代號與 1–10000 整數股。成交以次日一般開盤價估計，買賣各加減 5 基點滑價。費率 0.1425%，每筆最低 1 元，整張及零股分計。'
            '賣出稅率為股票 0.3%、股票 ETF 0.1%、債券 ETF 0%。HOLD 的 symbol 為 null、quantity 為 0。reason 使用一句繁體中文，confidence 為 0 至 1。')
    return dict(model=MODEL,think=False,stream=False,format=SCHEMA,options=dict(temperature=0.2,num_ctx=4096,num_predict=384,seed=seed),
                messages=[dict(role='system',content=system),dict(role='user',content=enc(obs))])
def parse(wire):
    try:
        r=json.loads(wire)
        if r.get('model')!=MODEL or not r['done'] or r.get('done_reason')!='stop':raise ValueError('模型輸出未完整結束')
        if r.get('prompt_eval_count',0)+r.get('eval_count',0)>=4096:raise ValueError('context window exhausted')
        o=json.loads(r['message']['content'])
        if set(o)!=set(FIELDS) or o['action'] not in ('BUY','SELL','HOLD'):raise ValueError('invalid response fields/action')
        if type(o['quantity'])!=int or not isinstance(o['reason'],str) or not 0<len(o['reason'].strip())<=300:raise ValueError('invalid quantity or reason')
        if type(o['confidence']) not in (int,float) or not math.isfinite(o['confidence']) or not 0<=o['confidence']<=1:raise ValueError('invalid confidence')
        if o['action']=='HOLD':
            if o['symbol'] is not None or o['quantity']!=0:raise ValueError('invalid HOLD')
        elif o['symbol'] not in CODES or not 1<=o['quantity']<=10000:raise ValueError('invalid symbol or size')
        return o,None
    except (ValueError,KeyError,TypeError) as e:return None,str(e)
def settle(prior,order,error,m,i):
    state=deepcopy(prior);d=m['days'][i+1];bars=m['bars'][d]
    entitlement=sum((D(e['per_share'])*state['positions'].get(e['symbol'],0) for e in m['events'] if e['ex_date']==d),D(0))
    state['dividends_earned']=str(D(state['dividends_earned'])+entitlement)
    S.apply_actions(state,d,m['events'])
    rec={'status':'INVALID' if error else 'HOLD','filled_shares':0,'gross':'0','commission':'0','tax':'0','odd_shares':0,'error':error}
    if order and order['action']!='HOLD':
        c=order['symbol'];qty=order['quantity']
        legs=[n for n in (qty//1000*1000,qty%1000) if n]
        trial=deepcopy(state); gross=fee=tax=D(0)
        for n in legs:
            o=S.ShareOrder(action=order['action'],symbol=c,shares=n,reason=order['reason'])
            leg=engine.execute(trial,o,bars,CODES,BASE,m['instruments'])
            if leg['status']!='FILLED':
                rec.update(status='REJECTED',error=leg['error']);break
            gross+=D(leg['gross']);fee+=D(leg['commission']);tax+=D(leg['tax'])
        else:
            held=state['positions'].get(c,0);cost=D(state['cost'].get(c,'0'))
            if order['action']=='BUY':trial['cost'][c]=str(cost+gross+fee)
            else:
                released=cost if qty==held else cost*qty/held
                if qty==held:trial['cost'].pop(c)
                else:trial['cost'][c]=str(cost-released)
                trial['realized']=str(D(trial['realized'])+gross-fee-tax-released)
            state=trial
            rec.update(status='FILLED',gross=str(gross),commission=str(fee),tax=str(tax),filled_shares=qty,price=leg['price'],odd_shares=qty%1000)
    val=S.value(state,bars)
    val.update(unrealized=str(D(val['holdings_value'])-sum(map(D,state['cost'].values()),D(0))),realized=state['realized'],dividends_earned=state['dividends_earned'])
    return state,rec,val
def result_path(run,agent,i):
    return ROOT/'raw'/run/agent/f'{i:02d}.json'
def infer(key,request):
    _,run,aid,i=key
    path=result_path(run,aid,i)
    if path.exists():
        packet=read(path)
        if enc(packet['request'])!=enc(request):raise ValueError('request differs on resume')
        return packet
    seal(path.with_suffix('.request.json'),request)
    for attempt in range(3):
        t=now()
        try:wire=api('chat',request)
        except Exception as e:
            body=e.read().decode(errors='replace') if hasattr(e,'read') else None
            save(path.with_name(path.stem+'.transport.'+uuid.uuid4().hex+'.json'),dict(started=t,ended=now(),error=str(e),response=body))
            if attempt==2:raise
            time.sleep(2**attempt);continue
        packet={'request':request,'response_raw':wire,'started':t,'ended':now(),'model_digest':DIGEST}
        seal(path,packet)
        return packet
def persist(db,key,packet,state,m):
    exp,run,aid,i=key;order,err=parse(packet['response_raw'])
    new,execution,val=settle(state,order,err,m,i)
    account_gain=D(val['equity'])-D(state.get('initial_cash',0)) if 'initial_cash' in state else None
    if account_gain is not None:
        assert abs(account_gain-D(val['realized'])-D(val['unrealized'])-D(val['dividends_earned']))<D('0.000001')
    decision=order or {'action':None,'symbol':None,'quantity':None,'reason':None,'confidence':None}
    with db.transaction():
        db.execute(f'insert into {P}daily_decisions values (%s,%s,%s,%s,%s,%s,%s,%s,%s)',(*key,m['days'][i],m['days'][i+1],enc(decision),enc(packet['request']),packet['response_raw']))
        db.execute(f'insert into {P}transactions values (%s,%s,%s,%s,%s)',(*key,enc(execution)))
        db.execute(f'insert into {P}portfolio_daily values (%s,%s,%s,%s,%s,%s)',(*key,enc(new),enc(val)))
        if execution['error']:
            db.execute(f'insert into {P}error_logs values (%s,%s,%s,%s,%s,%s,%s)',(*key,execution['status'],'decision',execution['error']))
        for f in result_path(run,aid,i).parent.glob(f'{i:02d}.transport.*.json'):
            db.execute(f'insert into {P}error_logs values (%s,%s,%s,%s,%s,%s,%s) on conflict do nothing',(*key,'TRANSPORT',f.stem,read(f)['error']))
    return new
def register(db,c,m,people):
    code=Path(__file__).resolve().parent
    with db.transaction():
        db.execute((code/'schema.sql').read_text(encoding='utf8'))
        db.execute(f'insert into {P}experiment_config values (%s,%s) on conflict do nothing',(EXP,enc(c)))
        assert enc(db.execute(f'select config from {P}experiment_config where experiment_id=%s',(EXP,)).fetchone()['config'])==enc(c)
        db.execute(f'insert into {P}market_snapshot_manifest values (%s,%s,%s) on conflict do nothing',(EXP,c['market_sha256'],enc(m)))
        for a in people:db.execute(f'insert into {P}experiment_agents values (%s,%s,%s) on conflict do nothing',(EXP,a['agent_id'],enc(a)))
        for run,seed in [('PILOT',37),('R1',37),('R2',38),('R3',39)]:
            db.execute(f'insert into {P}simulation_runs values (%s,%s,%s,%s) on conflict do nothing',(EXP,run,seed,'pilot' if run=='PILOT' else 'formal'))
def simulate(db,m,people,pilot=False):
    runs=[('PILOT',37)] if pilot else [('R1',37),('R2',38),('R3',39)]
    size=3 if pilot else 60
    completed={(r['run_id'],r['agent_id'],r['day_index']):r['state'] for r in db.execute(f'select run_id,agent_id,day_index,state from {P}portfolio_daily where experiment_id=%s and run_id=any(%s)',(EXP,[r for r,_ in runs]))}
    states={(run,p['agent_id']):{**initial(p),'initial_cash':p['initial_cash']} for run,_ in runs for p in people}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for i in range(size):
            pending=[]
            for run,seed in runs:
                for p in people:
                    pair=(run,p['agent_id'])
                    if (*pair,i) in completed:
                        states[pair]=completed[*pair,i];continue
                    key=(EXP,*pair,i)
                    req=make_request(p,states[pair],m,i,seed)
                    pending.append((key,req))
            # At most three independent chats in flight. Keep ledger commits on this one connection.
            for off in range(0,len(pending),3):
                batch=[(k,pool.submit(infer,k,r)) for k,r in pending[off:off+3]]
                for key,f in batch:
                    pair=(key[1],key[2])
                    states[pair]=persist(db,key,f.result(),states[pair],m)
                    completed[*pair,i]=states[pair]
                save(ROOT/('pilot_progress.json' if pilot else 'progress.json'),dict(completed=len(completed),target=size*len(runs)*len(people),last_update=now()))
            print('PILOT' if pilot else 'FORMAL',i+1,len(completed),flush=True)
    return len(completed)
def test_logic(m,p):
    state={**initial(p),'initial_cash':p['initial_cash']}
    def order(act,c,n):return dict(action=act,symbol=c,quantity=n,reason='test',confidence=0.5)
    s,b,v=settle(state,order('BUY','006208',1),None,m,0)
    assert b['filled_shares']==1 and b['odd_shares']==1 and b['commission']=='1'
    s,b,v=settle(s,order('SELL','006208',1),None,m,1)
    assert b['filled_shares']==1 and not s['positions'] and not s['cost']
    assert settle(state,order('SELL','006208',1),None,m,0)[1]['status']=='REJECTED'
    assert settle(state,order('BUY','2330',10000),None,m,0)[1]['status']=='REJECTED'
    for sym,rate in [('2330','0.003'),('006208','0.001'),('00719B','0')]:
        s=deepcopy(state);s['positions'][sym]=1000;s['cost'][sym]='100000'
        _,b,_=settle(s,order('SELL',sym,1000),None,m,0)
        assert D(b['tax'])==(D(b['gross'])*D(rate)).quantize(D(1),rounding=S.ROUND_HALF_UP)
    e=next(x for x in m['events'] if x['symbol'] not in CODES[:3] and x['ex_date']>m['days'][0])
    s=deepcopy(state);s['positions'][e['symbol']]=10
    S.apply_actions(s,e['ex_date'],[e]);S.apply_actions(s,e['pay_date'],[e])
    assert D(s['cash'])==D(state['cash'])+10*D(e['per_share'])
    req=make_request(p,state,m,0,37)
    assert len(req['messages'])==2 and json.loads(req['messages'][1]['content'])['人格']==p['agent_input']
    other=dict(m,bars={m['days'][0]:m['bars'][m['days'][0]]})
    assert make_request(p,state,other,0,37)==req
def run_study(db,c,m,people):
    assert db.execute('select pg_try_advisory_lock(hashtext(%s)) as ok',(EXP,)).fetchone()['ok']
    try:
        register(db,c,m,people)
        test_logic(m,people[0])
        simulate(db,m,people[:1],True)
        before=db.execute(f"select count(*) n from {P}daily_decisions where experiment_id=%s and run_id='PILOT'",(EXP,)).fetchone()['n']
        assert before==3 and simulate(db,m,people[:1],True)==3
        pilot=db.execute(f"select d.decision,p.valuation from {P}daily_decisions d join {P}portfolio_daily p using(experiment_id,run_id,agent_id,day_index) where experiment_id=%s and run_id='PILOT'",(EXP,)).fetchall()
        assert len(pilot)==3 and all(r['decision']['action'] in ('BUY','SELL','HOLD') for r in pilot)
        seal(ROOT/'preflight_pass.json',dict(pilot_decisions=3,resume_count=3,portfolio_rows=len(pilot),market_rows=854))
        assert simulate(db,m,people)==4500
        from report_v2 import publish
        publish(db,c,m,people)
    finally:db.execute('select pg_advisory_unlock(hashtext(%s))',(EXP,))
