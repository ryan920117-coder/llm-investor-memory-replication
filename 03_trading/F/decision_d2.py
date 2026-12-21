"""C2 / D3 V4 decision loop = D2b code (C logic + optional D2_CHAT_V2 group chat) with FULL MEMORY instead of FinMem retrieval.

Full memory (user decision 2026-12-14, "C 組想做完全記憶，每次實驗都記所有天數"):
  * the prompt lists every earlier trading day of the run (C's 5-day working-memory record format, all days 1..i) under FULL_KEY;
  * every 10-day reflection already available is listed under REFL_KEY (none dropped, no decay, no retrieval ranking);
  * nothing is ever removed for length: a prompt that does not fit num_ctx - num_predict stops the run (context_incompatible.json);
  * D3 (chat on): the messages an agent validly cited on a day are listed in that day's record (they are also stored as chat memory C{day});
  * C2 (chat off): no posting, no snapshot, no chat block, no used_chat_message_ids; otherwise identical code to D3;
  * num_ctx from configs/group.json (32768), num_predict 768 for C2 and D3 alike; the frozen parser's total-token check is applied at num_ctx.
FinMem's event/reflection/chat memories, embeddings and query logs are still written (same tables as C/D2) but never ranked, decayed or promoted.
C's approved reflection addendum (c_reflection_resume_v1) is applied in-line after the three standard attempts.
"""
import copy,json,random,sqlite3,hashlib
from decimal import Decimal as D
import numpy as np
from preflight import *
from common import request as b_request,profile,exposure,register,DAILY
from memory_io import tables,scoped,put,embed,packet,stamp
from finmem import fresh,retrieve,transition,ids_valid,LAYERS
from frozen_engine import load_engine
from analyze_risk_exposure import MarketRisk
import pandas as pd
import chat  # D2
import history  # D3H: 60-day OHLCV history in post and decision prompts
import emotion  # E: rule-based emotion state (emotion_spec.json) in post and decision prompts
GROUP=read(HERE/'configs/group.json')  # {group, chat, memory:'full', num_ctx}
CHAT=bool(GROUP['chat']);assert GROUP['memory']=='full'
NUM_CTX=int(GROUP['num_ctx'])
FULL_KEY='過去所有交易日的個人經驗'
REFL_KEY='全部階段反思（長期記憶）'
FULL_NOTE='「過去所有交易日的個人經驗」依日期列出本次模擬開始以來你每一個交易日的決策與結果，未刪減；「全部階段反思（長期記憶）」列出已完成的所有階段反思。'
NUM_PREDICT=768  # D2
MEMORY_NOTE='長期記憶僅供參考。維持既有人物財務限制。只在確實參考時，於 used_memory_ids 填寫本次提供的記憶 ID，可填空陣列。'
GUIDANCE=read(HERE/'configs/reflection_addendum.json')['guidance']
PILOT_DAYS=12
def invalid_reflection(pkt,sources,limit):
    try:
        w=json.loads(pkt['response_raw']);ans=json.loads(w['message']['content'])
        if w['done_reason']!='stop' or not 0<w['prompt_eval_count']<limit:return 'incomplete response or context overflow'
        if not ans['summary'].strip() or not ans['source_event_ids'] or not ids_valid(ans['source_event_ids'],sources):return 'missing summary or invalid sources'
        for f in ('lessons','uncertainties'):
            if not isinstance(ans[f],list) or not all(isinstance(x,str) for x in ans[f]):return 'invalid '+f
    except (ValueError,TypeError,KeyError,AttributeError) as err:return str(err)
    return None
def prepare(engine,cfg,db,root,group,i,m,p,beta,seed):
    """Context shared by post() and decision() of one Agent-Day (C logic). Memory state does not change between them."""
    ident,execution,aid,run=group
    day,fill=m['days'][i:i+2];prefix=' where experiment_id=? and execution_id=? and agent_id=? and run_id=?'
    def prev(table,col):return db.execute('select '+col+' from '+table+prefix+' and day_index=?',(*group,i-1)).fetchone()[0]
    events=[json.loads(v[0]) for v in db.execute('select event from memory_events'+prefix+' and day_index<? order by day_index',(*group,i)).fetchall()]
    assert [e['day_index'] for e in events]==list(range(i));last=events[-5:]  # last 5: risk profile / RPI exactly as C
    state=json.loads(prev('portfolio_daily','state')) if i else {**engine.initial(p),'initial_cash':p['initial_cash']}
    now,risk,rpi=profile(p['agent_input'],beta,last,prev('daily_rpi','current_rpi') if i else None)
    orig=engine.make_request(p,state,m,i,seed);base,full=b_request(orig,p['agent_input'],now,events,aid,run,day)  # same record format and isolation check, all days
    base['options'].update(num_ctx=cfg['params']['num_ctx'],num_predict=cfg['params']['num_predict'])  # D2
    ob=json.loads(base['messages'][1]['content'])
    mem={x['id']:x for x in scoped(db,'long_memory',group)}
    for e,w in zip(events,full):
        w.update(拒單原因=e['rejection'],帳戶收盤價值=e['equity_after'])
        cm=mem.get(f"C{e['day_index']+1:02d}")
        if CHAT and cm:
            assert cm['kind']=='chat' and cm['origin']==e['day_index'] and cm['available_at']<=day
            w['當日引用的群組訊息']=json.loads(cm['text'])['引用的群組訊息']
    working=full[-5:]
    ob={(FULL_KEY if k=='最近五個交易日的個人經驗' else k):(full if k=='最近五個交易日的個人經驗' else v) for k,v in ob.items()}
    base['messages'][0]['content']+=FULL_NOTE
    # Query embedding kept as in C (logged in query_embeddings); it ranks nothing under full memory.
    query=enc({**{k:v for k,v in ob.items() if k!=FULL_KEY},'任務':'依當前帳戶與市場獨立選擇下一交易日行動。'})
    qh,q,hit=embed(db,root,query)
    candidates=[]  # no FinMem ranking, decay or promotion
    selected=[dict(id=x['id'],layer=x['layer']) for x in sorted(mem.values(),key=lambda x:(x['origin'],x['id'])) if x['kind']=='reflection' and x['available_at']<=day]
    states=[json.loads(v[0]) for v in db.execute('select state from portfolio_daily'+prefix+' and day_index<? order by day_index',(*group,i)).fetchall()]
    est=emotion.compute(events,states,m['days'],i,aid)  # F: persona sensitivity; E: only records of days < i (fills up to the close of day i)
    epath=root/'emotion_states'/run/aid/(day+'.json')
    if epath.exists():assert read(epath)==json.loads(json.dumps(est)),('emotion state not reproducible',aid,day)
    else:write(epath,est)
    ob={**ob,**history.block(day),**emotion.block(est)}  # D3H history + E emotion, after the (unchanged) query embedding; post and decision share ob
    return dict(day=day,fill=fill,prev=prev,last=last,events=events,state=state,now=now,risk=risk,rpi=rpi,base=base,working=working,ob=ob,
                query=query,qh=qh,hit=hit,mem=mem,candidates=candidates,selected=selected)
def post(engine,cfg,db,root,group,i,m,p,beta,seed):  # D2
    """One group message per Agent-Day, written before anyone decides; sees only the agent's own context, never peer posts."""
    ident,execution,aid,run=group;day=m['days'][i]
    if db.execute('select 1 from chat_posts where experiment_id=? and execution_id=? and agent_id=? and run_id=? and id=?',(*group,day)).fetchone():return False
    x=prepare(engine,cfg,db,root,group,i,m,p,beta,seed);selected=list(x['selected']);pops=0
    limit=cfg['params']['num_ctx']-cfg['params']['num_predict']
    while True:
        extra=[dict(memory_id=r['id'],layer=r['layer'],experience=x['mem'][r['id']]['text']) for r in selected]
        req=dict(model=x['base']['model'],think=False,stream=False,format=chat.post_format(),options=copy.deepcopy(x['base']['options']),
                 messages=[dict(role='system',content=chat.POST_SYSTEM),dict(role='user',content=enc({**x['ob'],REFL_KEY:extra}))])
        path=root/'raw_chat'/run/aid/(day+f'.top{len(selected)}.json')
        pkt=packet(path,req);wire=json.loads(pkt['response_raw'])
        if 0<wire['prompt_eval_count']<limit:break
        write(root/'reports/context_incompatible.json',dict(day=day,tokens=wire['prompt_eval_count'],aid=aid,run=run,phase='post'))
        raise ValueError('Full memory does not fit the context window (post)')
    try:
        assert wire['done_reason']=='stop'
        msg=json.loads(wire['message']['content'])['message'];status,reason=chat.check_message(msg)
    except (KeyError,ValueError,TypeError,AssertionError) as err:
        msg,status,reason=None,'invalid',str(err) or 'parse error'
    rec=dict(day=i,trade_date=day,message=msg if isinstance(msg,str) else None,status=status,reason=reason,prompt_tokens=wire['prompt_eval_count'],
             eval_count=wire.get('eval_count'),memory_pops=pops,memory_offered=[r['id'] for r in selected],raw=str(path.relative_to(root)),
             raw_sha256=sha(path) if path.exists() else None)
    with db:put(db,'chat_posts',group,day,rec)
    return True
def decision(engine,cfg,db,root,group,i,m,p,beta,model,seed,snap,snap_sha):
    ident,execution,aid,run=group
    day,fill=m['days'][i:i+2];key=(*group,day,i);prefix=' where experiment_id=? and execution_id=? and agent_id=? and run_id=?'
    if db.execute('select 1 from checkpoints'+prefix+' and trade_date=?',(*group,day)).fetchone():return False
    x=prepare(engine,cfg,db,root,group,i,m,p,beta,seed)  # D2: same C context, factored out of this function
    prev=x['prev'];last=x['last'];state=x['state'];now,risk,rpi=x['now'],x['risk'],x['rpi'];base,working,ob=x['base'],x['working'],x['ob']
    query,qh,hit,mem,candidates,selected=x['query'],x['qh'],x['hit'],x['mem'],x['candidates'],x['selected'];uses=[('query',qh,hit)]
    if CHAT:
        rows_chat,offered_social,others=chat.view(snap,aid)  # D2
        if snap['trade_date']!=day or snap['day_index']!=i or snap['run_id']!=run or snap['experiment_id']!=ident:raise ValueError('chat snapshot scope violation')
    else:
        assert snap is None;rows_chat,offered_social,others=[],[],[]
    pops=0
    while True:
        offered=[x['id'] for x in selected]
        extra=[dict(memory_id=r['id'],layer=r['layer'],experience=mem[r['id']]['text']) for r in selected]
        req=copy.deepcopy(base);obs={**ob,REFL_KEY:extra}
        if CHAT:obs.update(chat.block(rows_chat))  # D2
        req['messages'][0]['content']+=MEMORY_NOTE+(chat.SYSTEM_NOTE if CHAT else '')  # D2 appends one sentence
        req['messages'][1]['content']=enc(obs)
        req['format']['properties']['used_memory_ids']={'type':'array','items':{'type':'string','enum':offered} if offered else {'type':'string'},'maxItems':len(offered)}
        if CHAT:req['format']['properties']['used_chat_message_ids']=chat.schema(offered_social)  # D2
        req['format']['required']+=['used_memory_ids','used_chat_message_ids'] if CHAT else ['used_memory_ids']
        path=root/'raw_responses'/run/aid/(day+f'.top{len(selected)}.json')
        pkt=packet(path,req);wire=json.loads(pkt['response_raw'])
        if 0<wire['prompt_eval_count']<cfg['params']['num_ctx']-cfg['params']['num_predict']:break
        write(root/'reports/context_incompatible.json',dict(day=day,tokens=wire['prompt_eval_count'],aid=aid,run=run,phase='decision'))
        raise ValueError('Full memory does not fit the context window')
    write(root/'raw_prompts'/run/aid/(day+'.json'),req)
    raw_social=None;svalid=False
    try:
        obj=json.loads(wire['message']['content']);ids=obj.pop('used_memory_ids');raw_social=obj.pop('used_chat_message_ids') if CHAT else []
        valid=ids_valid(ids,offered);svalid=chat.cite_valid(raw_social,offered_social) if CHAT else True  # D2
        stripped=copy.deepcopy(wire);stripped['message']['content']=enc(obj)
        # D2: the frozen A parser hard-codes the C window (prompt+output >= 4096 -> 'context window exhausted').
        # D2 applies the same rule at its own num_ctx, then hands the frozen parser a copy without token counts
        # so every other frozen check (model, done_reason, fields, HOLD, symbol, size) runs unchanged. Raw response is kept as received.
        if wire.get('prompt_eval_count',0)+wire.get('eval_count',0)>=cfg['params']['num_ctx']:order,error=None,'context window exhausted'
        else:
            for k in ('prompt_eval_count','eval_count'):stripped.pop(k,None)
            order,error=engine.parse(enc(stripped))
    except (KeyError,ValueError,TypeError) as err:
        order,error,ids,valid=None,str(err),[],False
    if not valid:ids=[]
    sids=list(raw_social) if svalid else []
    if not order:ids=[];sids=[]
    updated,ex,val=engine.settle(state,order,error,m,i)
    dec=order or dict(action=None,symbol=None,quantity=None,reason=None)
    initial=D(str(p['initial_cash']));equity=D(val['equity']);before=D(last[-1]['equity_after']) if last else initial
    assert abs(equity-initial-D(val['realized'])-D(val['unrealized'])-D(val['dividends_earned']))<D('.000001')
    e=dict(**dec,agent_id=aid,run_id=run,execution_id=EXEC,day_index=i,decision_date=day,fill_date=fill,available_at=fill+' close',status=ex['status'],rejection=ex['error'],execution_price=ex.get('price'),filled_shares=ex['filled_shares'],commission=ex['commission'],tax=ex['tax'],realized_pnl=val['realized'],unrealized_pnl=val['unrealized'],equity_before=str(before),equity_after=str(equity),equity_change=str(equity-before),daily_return_pct=float(100*(equity/before-1)))
    econ,active=exposure(model,m,day,fill,updated,ex,val,dec,prev('portfolio_risk_exposure','risk_annual_pct') if i else 0.)
    mid=f'E{i+1:02d}'; summary=enc({k:e[k] for k in ('decision_date','fill_date','action','symbol','quantity','reason','status','rejection','daily_return_pct','equity_change')})
    new=fresh(mid,'event',i,fill,summary,e['daily_return_pct'])
    h,_,cached=embed(db,root,summary);new['hash']=h;uses.append(('event',h,cached))
    reflection=None;addendum=None
    if (i+1)%10==0:
        past=[json.loads(v[0]) for v in reversed(db.execute('select event from memory_events'+prefix+' order by day_index desc limit 9',group).fetchall())]+[e]
        assert len(past)==10 and all(z['fill_date']<=fill for z in past)
        real={f"E{z['day_index']+1:02d}":{k:z[k] for k in ('decision_date','fill_date','action','symbol','reason','status','equity_change','daily_return_pct')} for z in past}
        arr=lambda item:{'type':'array','items':item}
        fields={'summary':{'type':'string'},'lessons':arr({'type':'string'}),'uncertainties':arr({'type':'string'}),'source_event_ids':{**arr({'type':'string','enum':list(real)}),'minItems':1}}
        rr=dict(model=cfg['model'],think=False,stream=False,options={**cfg['params'],'seed':seed},format=dict(type='object',properties=fields,required=list(fields),additionalProperties=False),messages=[dict(role='system',content='你在進行階段性反思。只用提供的十個已知事件，列出可追溯的教訓、不確定性及實際來源 ID。以精簡繁體中文撰寫，避免推定單次交易證明普遍規律。'),dict(role='user',content=enc(real))])
        for attempt in range(3):
            rp=root/'raw_reflections'/run/aid/(day+f'.{attempt}.json')
            rpacket=packet(rp,rr);w=json.loads(rpacket['response_raw'])
            try:
                ans=json.loads(w['message']['content'])
                assert w['done_reason']=='stop' and 0<w['prompt_eval_count']<cfg['params']['num_ctx']-cfg['params']['num_predict'] and ans['summary'].strip() and ans['source_event_ids'] and ids_valid(ans['source_event_ids'],real)
                assert all(isinstance(ans[k],list) and all(isinstance(x,str) for x in ans[k]) for k in ('lessons','uncertainties'))
                break
            except (KeyError,ValueError,AssertionError,TypeError):
                if attempt==2:
                    # C approved addendum v1: up to three extra short-answer attempts; every original is retained.
                    folder=root/'raw_reflections_recovery_v1'/run/aid;accepted=None;trail=[]
                    for k,instruction in enumerate(GUIDANCE,1):
                        req2=copy.deepcopy(rr);req2['messages'][0]['content']+=instruction
                        dest=folder/(day+f'.extra{k}.json');xp=packet(dest,req2);reason=invalid_reflection(xp,real,cfg['params']['num_ctx']-cfg['params']['num_predict'])
                        trail.append(dict(file=str(dest.relative_to(root)),sha256=sha(dest),reason=reason or 'accepted'))
                        print('REFLECTION ADDENDUM',aid,run,day,trail[-1],flush=True)
                        if reason is None:accepted=xp;break
                    if accepted is None:raise RuntimeError('All three additional reflections failed validation: '+str(rp))
                    ans=json.loads(json.loads(accepted['response_raw'])['message']['content']);addendum=trail;break
                rr=copy.deepcopy(rr);rr['messages'][0]['content']+='請縮短輸出並逐一核對所列來源 ID。'
        rid=f'F{i+1:02d}';reflection=fresh(rid,'reflection',i+1,fill,enc(ans));reflection['source_event_ids']=ans['source_event_ids']
        hh,_,cached=embed(db,root,reflection['text']);reflection['hash']=hh;uses.append(('reflection',hh,cached))
    chatmem=None  # D2: validly cited messages -> one Shallow chat memory in the observer's own FinMem
    if sids:
        cited=[[e['alias'],e['text']] for e in others if e['message_id'] in sids]
        chatmem=fresh(f'C{i+1:02d}','chat',i,day,enc({'decision_date':day,'引用的群組訊息':cited}),0)
        hc,_,cached=embed(db,root,chatmem['text']);chatmem['hash']=hc;uses.append(('chat',hc,cached))
    tradeid='/'.join(map(str,(*group,day)))
    rows={'daily_decisions':(day,fill,enc({**dec,'used_memory_ids':ids,'used_chat_message_ids':sids}),enc(req),pkt['response_raw']),'transactions':(tradeid+'/o1' if dec['action'] in ('BUY','SELL') else None,tradeid+'/t1' if ex['status']=='FILLED' else None,enc(ex)),'portfolio_daily':(enc(updated),enc(val)),'dynamic_risk_profiles':(enc(risk),),'daily_rpi':rpi,'memory_events':(enc(e),),'memory_window_daily':(enc([z['decision_date'] for z in last]),enc(working)),'portfolio_risk_exposure':(econ[0],enc(econ[1])),'trade_induced_risk_change':(active[0],enc(active[1])),'checkpoints':(stamp(),)}
    own=db.execute('select record from chat_posts'+prefix+' and id=?',(*group,day)).fetchone()
    exposure_rec=dict(day=i,trade_date=day,snapshot_sha256=snap_sha,own_post_status=json.loads(own[0])['status'] if own else None,  # D2
                      shown=[dict(alias=e['alias'],author_id=e['author_id'],status=e['status'],message_id=e['message_id']) for e in others],
                      offered=offered_social,raw_cited=raw_social,valid_cited=sids,citation_valid=svalid,decision_valid=bool(order),
                      invalid_cited=[z for z in raw_social if z not in offered_social] if isinstance(raw_social,list) else raw_social,
                      rows_sha256=hashlib.sha256(enc(rows_chat).encode()).hexdigest(),chat_memory=chatmem['id'] if chatmem else None,
                      memory_pops=pops,memory_offered=offered,prompt_tokens=wire['prompt_eval_count'])
    with db:
        for table,tail in rows.items():
            values=(*key,*tail);db.execute(f'insert into {table} values('+','.join('?' for _ in values)+')',values)
        put(db,'query_embeddings',group,day,dict(hash=qh,query=query,day=i,available_at=day,prompt_tokens=wire['prompt_eval_count'],offered=offered))
        if CHAT:put(db,'chat_exposure',group,day,exposure_rec)  # D2
        for r in candidates:
            r.update(injected=r['id'] in offered,cited=r['id'] in ids,day=i)
            item=mem[r['id']];old=item.copy();update=transition(item,r,i)
            if update:
                put(db,'long_memory',group,item['id'],item,True)
                put(db,'memory_access_logs',group,day+item['id'],dict(day=i,id=item['id'],status=update,old=old,new=item))
                if update=='promoted':put(db,'memory_promotion_logs',group,day+item['id'],dict(day=i,id=item['id'],old=old['layer'],new=item['layer']))
        put(db,'memory_retrieval_logs',group,day,dict(day=i,candidates=candidates))
        put(db,'long_memory',group,mid,new)
        if chatmem:put(db,'long_memory',group,chatmem['id'],chatmem)  # D2
        put(db,'embedding_usage',group,day,uses)
        if reflection:
            put(db,'long_memory',group,rid,reflection)
            put(db,'memory_reflections',group,day,dict(day=i+1,available_at=fill,source_events=list(real),reflection=ans,addendum=addendum))
        if ex['error']:db.execute('insert into error_logs values(?,?,?,?,?,?,?,?)',(*key,ex['status'],ex['error']))
        if not valid:db.execute('insert into error_logs values(?,?,?,?,?,?,?,?)',(*key,'INVALID_CITATION','Original retained; no access credit'))
        if order and not svalid:db.execute('insert into error_logs values(?,?,?,?,?,?,?,?)',(*key,'INVALID_CHAT_CITATION','Original retained; no chat citation credit'))  # D2
    if ident.endswith('_PILOT') and (error or not valid or not svalid):raise RuntimeError('Pilot invalid decision or citation '+str(path))
    return True
def day_order(agents,i,pilot):
    """Formal: fixed A01..A25 (as C). Pilot: alternate forward / reversed / seeded shuffle to prove order independence."""
    agents=list(agents)
    if not pilot or i%3==0:return agents
    if i%3==1:return agents[::-1]
    random.Random(20261212+i).shuffle(agents);return agents
def run_sim(pilot=False,limit=None):
    root=HERE/'tests/pilot_chat' if pilot else HERE
    ident=EXP+'_PILOT' if pilot else EXP
    (root/'database').mkdir(exist_ok=True,parents=True)
    engine,c,m=load_engine(A);allp=read(A/'shared/personas/agents.json')
    c=copy.deepcopy(c);c['params'].update(num_ctx=NUM_CTX,num_predict=NUM_PREDICT)  # D2
    people={p['agent_id']:p for p in allp}
    runs=[('PILOT',37)] if pilot else list(zip(['R1','R2','R3'],c['seeds']))[:int(GROUP.get('runs',3))]  # D3H: user 2026-12-18, R1 first
    history.check(m)  # D3H
    co=read(HERE/'06_Frozen_Risk_Coefficients.json');beta={k:co['results'][k]['beta'] for k in DIMS}
    model=MarketRisk(pd.read_csv(HERE/'adjusted_prices.csv',dtype={'symbol':str,'date':str}))
    members=chat.roster(people)
    assert members==read(HERE/'configs/chat_roster.json')
    with sqlite3.connect(root/'database/D2_V4.sqlite3',timeout=60) as db:
        db.execute('pragma synchronous=FULL');register(db,ident,people,runs);tables(db);chat.tables(db);db.commit()
        for run,seed in runs:
            for i in range(PILOT_DAYS if pilot else 60):
                order=day_order(sorted(people),i,pilot)
                with db:db.execute('insert or ignore into execution_order values(?,?,?,?,?)',(ident,EXEC,run,i,enc(order)))
                if CHAT:
                    for aid in order:post(engine,c,db,root,(ident,EXEC,aid,run),i,m,people[aid],beta,seed)
                    snap,snap_sha,reused=chat.ensure(db,ident,run,i,m['days'],members,list(people))
                else:snap,snap_sha,reused=None,None,False
                for aid in order:
                    done=decision(engine,c,db,root,(ident,EXEC,aid,run),i,m,people[aid],beta,model,seed,snap,snap_sha)
                    if done and limit:
                        limit-=1
                        if not limit:return
                print('pilot' if pilot else 'formal',run,i+1,'snapshot',(snap_sha or 'none (chat off)')[:15],'reused' if reused else '',flush=True)
        assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
