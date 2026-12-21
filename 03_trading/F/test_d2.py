"""C2 / D3 full-memory tests (chat on = D3, chat off = C2; D2_CHAT_V2 no-filter chat) without the language model: the real A engine, ledger, FinMem and chat code run with scripted responses."""
import hashlib,json,random,sqlite3
import numpy as np
import pandas as pd
import pytest
from preflight import *
import chat
import decision_d2
from common import register
from memory_io import tables
from frozen_engine import load_engine
from analyze_risk_exposure import MarketRisk
AGENTS=[f'A{i:02d}' for i in range(1,26)]
ENGINE,CFG,MARKET=load_engine(A)
CFG=dict(CFG,params={**CFG['params'],'num_ctx':decision_d2.NUM_CTX,'num_predict':decision_d2.NUM_PREDICT})
PEOPLE={p['agent_id']:p for p in read(A/'shared/personas/agents.json')}
CO=read(HERE/'06_Frozen_Risk_Coefficients.json');BETA={k:CO['results'][k]['beta'] for k in DIMS}
MODEL=MarketRisk(pd.read_csv(HERE/'adjusted_prices.csv',dtype={'symbol':str,'date':str}))
POSTS={'A01':'0050 今天收高，我先觀望。','A02':'我買了5張0050','A04':'我的RPI偏低所以保守','A09':'債券ETF比較穩，考慮分批布局。'}
def test_roster_rule_and_files():
    r=chat.roster(AGENTS)
    assert [x['agent_id'] for x in r]==[a for _,a in sorted((hashlib.sha256(('D2_CHAT_V1|'+a).encode()).hexdigest(),a) for a in AGENTS)]
    assert [x['alias'] for x in r]==['成員%02d'%i for i in range(1,26)] and r==read(HERE/'configs/chat_roster.json')
    with pytest.raises(ValueError):chat.roster(AGENTS[:24])
@pytest.mark.parametrize('text,want',[('0050 今天漲 1.2%，我先觀望。','valid'),('分散配置比較穩','valid'),('0050股價回落，考慮分批布局','valid'),
    ('我買了5張0050','valid'),('量能24萬手','valid'),('0050收103.85元','valid'),('持有100股','valid'),('帳上剩30萬','valid'),('風險分數3分','valid'),
    ('a'*61,'invalid'),('','invalid'),(None,'invalid')])
def test_message_check(text,want):assert chat.check_message(text)[0]==want
def scripted(aid,i,req):
    props=req['format']['properties']
    if 'summary' in props:                       # 10-day reflection
        return json.dumps({'summary':'十日回顧','lessons':['分批'],'uncertainties':['波動'],'source_event_ids':props['source_event_ids']['items']['enum'][:2]},ensure_ascii=False)
    if 'message' in props:                       # posting phase
        if aid=='A03':return 'not json'
        return json.dumps({'message':POSTS.get(aid,f'第{i+1}天先觀望，看看市場。')},ensure_ascii=False)
    offered=props.get('used_chat_message_ids',{'items':{}})['items'].get('enum',[])
    o=dict(action='HOLD',symbol=None,quantity=0,reason=f'維持現狀{aid}第{i+1}天',confidence=.5,used_memory_ids=[])
    if 'used_chat_message_ids' in props:o['used_chat_message_ids']=[]
    else:return json.dumps(dict(o,**({'action':'BUY','symbol':'0050','quantity':5,'reason':'小額買進'} if i==0 and aid=='A01' else {})),ensure_ascii=False)
    if i==0 and aid=='A01':o.update(action='BUY',symbol='0050',quantity=5,reason='小額買進')
    if aid=='A05':o['used_chat_message_ids']=offered[:2]
    if i>=1 and aid=='A06':o['used_chat_message_ids']=['Mdeadbeef00']
    if i>=1 and aid=='A07':o['used_chat_message_ids']=[offered[0],offered[0]]
    if i>=1 and aid=='A08':o['used_chat_message_ids']=offered[:6]
    return json.dumps(o,ensure_ascii=False)
TOKENS={}
def fake_packet(path,req):
    if path.exists():
        pkt=read(path);assert pkt['request']==req;return pkt
    aid=path.parent.name;day=path.name.split('.')[0];i=MARKET['days'].index(day)
    pe,ev=TOKENS.get((aid,i),(1000,60)) if 'used_memory_ids' in req['format']['properties'] else (1000,60)
    wire=dict(model=CFG['model'],done=True,done_reason='stop',prompt_eval_count=pe,eval_count=ev,message=dict(role='assistant',content=scripted(aid,i,req)))
    pkt=dict(request=req,response_raw=enc(wire));write(path,pkt);return pkt
def fake_embed(db,root,text):
    hh=hashlib.sha256(text.encode()).hexdigest();v=np.random.default_rng(int(hh[:8],16)).normal(size=8).astype('<f4');v/=np.linalg.norm(v)
    with db:db.execute('insert or ignore into memory_embeddings values(?,?,?,?)',(hh,'test',text,v.tobytes()))
    return hh,v,False
def simulate(tmp,monkeypatch,orders,runs=(('R1',37),),days=3,ident='TEST_D2',chat_on=True):
    monkeypatch.setattr(decision_d2,'packet',fake_packet);monkeypatch.setattr(decision_d2,'embed',fake_embed);monkeypatch.setattr(decision_d2,'CHAT',chat_on)
    members=chat.roster(AGENTS)
    db=sqlite3.connect(tmp/'t.sqlite3');register(db,ident,PEOPLE,list(runs));tables(db);chat.tables(db);db.commit()
    for run,seed in runs:
        for i in range(days):
            if chat_on:
                for aid in orders(i):decision_d2.post(ENGINE,CFG,db,tmp,(ident,EXEC,aid,run),i,MARKET,PEOPLE[aid],BETA,seed)
                snap,digest,_=chat.ensure(db,ident,run,i,MARKET['days'],members,AGENTS)
            else:snap,digest=None,None
            for aid in orders(i):
                assert decision_d2.decision(ENGINE,CFG,db,tmp,(ident,EXEC,aid,run),i,MARKET,PEOPLE[aid],BETA,MODEL,seed,snap,digest)
    return db,members
def blocks(tmp,run='R1'):
    out={}
    for f in sorted((tmp/'raw_prompts'/run).rglob('*.json')):
        obs=json.loads(read(f)['messages'][1]['content']);out[(f.parent.name,f.stem)]=obs.get(chat.BLOCK)
    return out
def test_end_to_end_chat(tmp_path,monkeypatch):
    db,members=simulate(tmp_path,monkeypatch,lambda i:AGENTS)
    d0,d1,d2=MARKET['days'][:3];alias={x['agent_id']:x['alias'] for x in members}
    st={a:json.loads(r)['status'] for a,r in db.execute('select agent_id,record from chat_posts where id=?',(d0,))}
    assert st['A01']=='valid' and st['A02']=='valid' and st['A03']=='invalid' and st['A04']=='valid' and st['A09']=='valid'  # V2: nothing filtered
    # posting prompts never contain the chat block or any same-session post; earlier sessions reach them only as cited chat memories
    for f in (tmp_path/'raw_chat').rglob('*.json'):
        i=MARKET['days'].index(f.name.split('.')[0]);req=read(f)['request'];text=enc(req);obs=json.loads(req['messages'][1]['content'])
        assert chat.BLOCK not in obs and chat.NEUTRAL not in text and f'第{i+1}天先觀望' not in text
        if i==0:assert '觀望，看看市場' not in text and '債券ETF比較穩' not in text
        assert all(m['memory_id'][0]=='F' for m in obs[decision_d2.REFL_KEY]) and decision_d2.FULL_KEY in obs and '最近五個交易日的個人經驗' not in obs
        if '觀望，看看市場' in text:assert any('當日引用的群組訊息' in h for h in obs[decision_d2.FULL_KEY])
    # every decision sees the other 24 members of the same session, own post excluded, filtered/invalid without ID
    b=blocks(tmp_path)
    for (a,d),blk in b.items():
        assert blk[0]==chat.NEUTRAL and blk[1]==chat.FIELDS and len(blk[2:])==24
        rows={r[1]:r for r in blk[2:]};assert alias[a] not in rows and [r[1] for r in blk[2:]]==[x['alias'] for x in members if x['agent_id']!=a]
        if a!='A02':assert rows[alias['A02']][2]==POSTS['A02'] and rows[alias['A02']][0].startswith('M')  # shown verbatim
        if a!='A03':assert rows[alias['A03']]==['',alias['A03'],chat.NO_POST]
        if a!='A01':assert rows[alias['A01']][2]==POSTS['A01'] and rows[alias['A01']][0].startswith('M')
        text=enc(blk);assert not any(x in text for x in AGENTS)
        if a!='A10':assert f'第{MARKET["days"].index(d)+1}天先觀望' in text
    # citations and chat memory: valid -> one Shallow chat memory with the cited texts; invalid -> none and logged
    rec={(a,d):json.loads(r) for a,d,r in db.execute('select agent_id,id,record from chat_exposure')}
    r5=rec[('A05',d1)];assert r5['citation_valid'] and len(r5['valid_cited'])==2 and r5['chat_memory']=='C02'
    mem={(a,k):json.loads(r) for a,k,r in db.execute('select agent_id,id,record from long_memory')}
    cm=mem[('A05','C02')];assert cm['kind']=='chat' and cm['layer']=='Shallow' and cm['available_at']==d1 and cm['base']==40
    cited=json.loads(cm['text'])['引用的群組訊息'];shown={r[0]:r[1:] for r in b[('A05',d1)][2:]}
    assert cited==[shown[x] for x in r5['valid_cited']]
    assert not rec[('A06',d1)]['citation_valid'] and rec[('A06',d1)]['invalid_cited']==['Mdeadbeef00'] and ('A06','C02') not in mem
    assert not rec[('A07',d1)]['citation_valid'] and ('A07','C02') not in mem and ('A09','C02') not in mem
    assert not rec[('A08',d1)]['citation_valid'] and rec[('A08',d1)]['valid_cited']==[] and ('A08','C02') not in mem   # more than 5 citations
    errs={(a,t) for a,t in db.execute('select agent_id,trade_date from error_logs where type=?',('INVALID_CHAT_CITATION',))}
    assert errs=={(a,d) for a in ('A06','A07','A08') for d in (d1,d2)}
    dec=json.loads(db.execute('select decision from daily_decisions where agent_id=? and trade_date=?',('A05',d1)).fetchone()[0])
    assert dec['used_chat_message_ids']==r5['valid_cited'] and dec['used_memory_ids']==[]
    # full memory: the messages cited on a day are listed in that day's record from the next day on, forever; nothing is ranked
    full=lambda a,d:json.loads(read(tmp_path/'raw_prompts'/'R1'/a/(d+'.json'))['messages'][1]['content'])[decision_d2.FULL_KEY]
    f2=full('A05',d2);assert [h['decision_date'] for h in f2]==[d0,d1] and f2[1]['當日引用的群組訊息']==cited and '當日引用的群組訊息' in f2[0]
    assert [h['decision_date'] for h in full('A05',d1)]==[d0] and full('A05',d0)==[] and all('當日引用的群組訊息' not in h for h in full('A10',d2))
    assert all(json.loads(r)['candidates']==[] for r, in db.execute('select record from memory_retrieval_logs'))
    # chat content never reaches the retrieval query; num_ctx 8192 on every request
    for q, in db.execute('select record from query_embeddings'):assert chat.BLOCK not in q and chat.NEUTRAL not in q and '觀望，看看市場' not in q
    for f in list((tmp_path/'raw_prompts').rglob('*.json')):
        r=read(f);assert r['options']['num_ctx']==decision_d2.NUM_CTX and r['options']['num_predict']==768 and r['format']['properties']['used_chat_message_ids']['maxItems']==5
    for f in list((tmp_path/'raw_chat').rglob('*.json')):assert read(f)['request']['options']['num_ctx']==decision_d2.NUM_CTX and read(f)['request']['options']['num_predict']==768
    # retry of the same post / checkpoint does not duplicate anything
    tabs=('chat_posts','chat_snapshots','chat_messages','checkpoints','transactions','chat_exposure','long_memory','error_logs')
    n=[db.execute('select count(*) from '+t).fetchone()[0] for t in tabs]
    snap,dg,reused=chat.ensure(db,'TEST_D2','R1',1,MARKET['days'],members,AGENTS);assert reused
    assert not decision_d2.post(ENGINE,CFG,db,tmp_path,('TEST_D2',EXEC,'A05','R1'),1,MARKET,PEOPLE['A05'],BETA,37)
    assert not decision_d2.decision(ENGINE,CFG,db,tmp_path,('TEST_D2',EXEC,'A05','R1'),1,MARKET,PEOPLE['A05'],BETA,MODEL,37,snap,dg)
    assert n==[db.execute('select count(*) from '+t).fetchone()[0] for t in tabs]
def test_order_independence(tmp_path,monkeypatch):
    a=tmp_path/'fwd';b=tmp_path/'rev';c=tmp_path/'mix';a.mkdir();b.mkdir();c.mkdir()
    simulate(a,monkeypatch,lambda i:AGENTS);simulate(b,monkeypatch,lambda i:AGENTS[::-1])
    simulate(c,monkeypatch,lambda i:random.Random(i).sample(AGENTS,25))
    assert blocks(a)==blocks(b)==blocks(c)
def test_snapshot_guards(tmp_path,monkeypatch):
    db,members=simulate(tmp_path,monkeypatch,lambda i:AGENTS,runs=(('R1',37),('R2',38)),days=2)
    s1=json.loads(db.execute("select snapshot from chat_snapshots where run_id='R1' and day_index=0").fetchone()[0])
    s2=json.loads(db.execute("select snapshot from chat_snapshots where run_id='R2' and day_index=0").fetchone()[0])
    assert s1['run_id']=='R1' and s2['run_id']=='R2' and not {e['message_id'] for e in s1['entries']}&{e['message_id'] for e in s2['entries']}-{None}
    # a session snapshot cannot be built until all 25 posts of that session exist
    db.execute("delete from chat_posts where run_id='R1' and agent_id='A25' and id=?",(MARKET['days'][1],));db.commit()
    with pytest.raises(RuntimeError):chat.ensure(db,'TEST_D2','R1',1,MARKET['days'],members,AGENTS)
    # resume reuses the stored snapshot; a later change to a stored post is detected, never back-filled
    assert chat.ensure(db,'TEST_D2','R1',0,MARKET['days'],members,AGENTS)[2]
    db.execute("update chat_posts set record=replace(record,'觀望','加碼') where run_id='R1' and agent_id='A10' and id=?",(MARKET['days'][0],));db.commit()
    with pytest.raises(RuntimeError):chat.ensure(db,'TEST_D2','R1',0,MARKET['days'],members,AGENTS)
def test_prompt_template_constant():
    spec=read(HERE/'configs/chat_spec.json')
    assert spec['neutral']==chat.NEUTRAL and spec['max_chars']==60 and spec['system_note']==chat.SYSTEM_NOTE and spec['post_system']==chat.POST_SYSTEM
    p=read(HERE/'01_D2_V4_Experiment_Config.json')['inference_params'];assert p['num_ctx']==decision_d2.NUM_CTX==read(HERE/'configs/group.json')['num_ctx']=={'C2':32768,'D3':65536,'D3H':81920,'E':81920,'F':81920}[read(HERE/'configs/group.json')['group']] and p['num_predict']==768==decision_d2.NUM_PREDICT and spec['max_cite']==5
    assert chat.cite_valid(['a'],['a','b']) and not chat.cite_valid(list('abcdef'),list('abcdefg')) and chat.schema(list('abcdefg'))['maxItems']==5
def test_token_window_num_ctx(tmp_path,monkeypatch):
    # D2 pilot attempt 2: a complete answer with prompt 3975 + output 158 was rejected by the frozen 4096 check
    monkeypatch.setitem(TOKENS,('A10',0),(3975,158));monkeypatch.setitem(TOKENS,('A11',0),(decision_d2.NUM_CTX-800,800))
    db,_=simulate(tmp_path,monkeypatch,lambda i:AGENTS,days=1)
    d0=MARKET['days'][0]
    errs={a:(t,m) for a,t,m in db.execute('select agent_id,type,detail from error_logs where trade_date=?',(d0,))}
    assert 'A10' not in errs and errs['A11']==('INVALID','context window exhausted')
    dec=lambda a:json.loads(db.execute('select decision from daily_decisions where agent_id=? and trade_date=?',(a,d0)).fetchone()[0])
    assert dec('A10')['action']=='HOLD' and dec('A11')['action'] is None
    raw=json.loads(read(next((tmp_path/'raw_responses/R1/A10').glob(d0+'.top*.json')))['response_raw']);assert raw['prompt_eval_count']==3975  # raw kept as received
def test_v2_no_filter_template():
    assert chat.SPEC=='D2_CHAT_V2' and chat.KEYWORDS==() and chat.NUMBER_UNIT is None
    assert '不要透露你的風險特質分數或帳戶金額' in chat.POST_SYSTEM and '打算怎麼操作（買進、賣出或觀望，以及哪一檔）和原因' in chat.POST_SYSTEM and '持股股數或任何個人財務數字' not in chat.POST_SYSTEM
    assert read(HERE/'configs/chat_spec.json')['content_filter'].startswith('none')

def test_full_memory_chat_off(tmp_path,monkeypatch):
    """C2: 11 sessions without chat; every prompt lists all earlier days and every available reflection; nothing chat-related exists."""
    db,_=simulate(tmp_path,monkeypatch,lambda i:AGENTS,days=11,chat_on=False)
    days=MARKET['days']
    for a in ('A01','A13','A25'):
        for i in range(11):
            req=read(tmp_path/'raw_prompts'/'R1'/a/(days[i]+'.json'));obs=json.loads(req['messages'][1]['content'])
            hist=obs[decision_d2.FULL_KEY];assert [h['decision_date'] for h in hist]==days[:i] and [h['reason'] for h in hist][1:]==[f'維持現狀{a}第{j+1}天' for j in range(1,i)]
            assert [m['memory_id'] for m in obs[decision_d2.REFL_KEY]]==(['F10'] if i==10 else []) and chat.BLOCK not in obs and '最近五個交易日的個人經驗' not in obs
            assert 'used_chat_message_ids' not in req['format']['properties'] and chat.SYSTEM_NOTE not in req['messages'][0]['content'] and decision_d2.FULL_NOTE in req['messages'][0]['content']
            assert req['options']['num_ctx']==decision_d2.NUM_CTX
    assert [db.execute('select count(*) from '+t).fetchone()[0] for t in ('chat_posts','chat_snapshots','chat_exposure','memory_reflections','checkpoints')]==[0,0,0,25,275]
    assert not list(tmp_path.glob('raw_chat/**/*.json')) and not db.execute('select count(*) from error_logs').fetchone()[0]
    # memory window table keeps C's last-5 record; risk profile still uses the last 5 days only
    w=json.loads(db.execute("select context from memory_window_daily where agent_id='A01' and day_index=10").fetchone()[0]);assert [x['decision_date'] for x in w]==days[5:10]
def test_full_memory_never_truncated(tmp_path,monkeypatch):
    monkeypatch.setitem(TOKENS,('A03',1),(decision_d2.NUM_CTX-700,60))
    with pytest.raises(ValueError,match='Full memory does not fit'):simulate(tmp_path,monkeypatch,lambda i:AGENTS,days=2,chat_on=False)
    assert read(tmp_path/'reports/context_incompatible.json')['aid']=='A03'
def test_group_file():
    g=read(HERE/'configs/group.json');assert g['memory']=='full' and g['num_ctx']=={'C2':32768,'D3':65536,'D3H':81920,'E':81920,'F':81920}[g['group']] and decision_d2.CHAT==g['chat'] and g['group'] in ('C2','D3','D3H','E','F') and g['chat']==(g['group'] in ('D3','D3H','E','F'))
    import setup_d2;assert setup_d2.FULL_NOTE_TEXT==decision_d2.FULL_NOTE and setup_d2.EXP==g['experiment_id']==EXP
def test_run_sim_chat_off_log_line(tmp_path,monkeypatch,capsys):
    """C2 pilot attempt 1 stopped after session 1 on the progress print (snapshot hash is None without chat)."""
    monkeypatch.setattr(decision_d2,'packet',fake_packet);monkeypatch.setattr(decision_d2,'embed',fake_embed);monkeypatch.setattr(decision_d2,'CHAT',False)
    monkeypatch.setattr(decision_d2,'PILOT_DAYS',2);monkeypatch.setattr(decision_d2,'HERE',tmp_path)
    for f in ('06_Frozen_Risk_Coefficients.json','adjusted_prices.csv','configs/chat_roster.json'):
        (tmp_path/f).parent.mkdir(parents=True,exist_ok=True);(tmp_path/f).write_bytes((HERE/f).read_bytes())
    decision_d2.run_sim(True)
    out=capsys.readouterr().out;assert 'pilot PILOT 1 snapshot none (chat off)' in out and 'pilot PILOT 2 snapshot none (chat off)' in out
    db=sqlite3.connect(tmp_path/'tests/pilot_chat/database/D2_V4.sqlite3');assert db.execute('select count(*) from checkpoints').fetchone()[0]==50
    assert db.execute('select count(*) from chat_posts').fetchone()[0]==0

def test_d3h_history_window_no_lookahead(tmp_path,monkeypatch):
    """D3H: every post and decision prompt carries the 60 trading days ending at the decision day; the in-simulation bars are the frozen snapshot."""
    import history
    history.check(MARKET)
    for i in (0,1,30,59):
        day=MARKET['days'][i];win=history.window(day)
        assert len(win)==60 and win[-1]==day and max(win)==day
        blk=history.block(day)[history.KEY];assert set(blk)=={'欄位說明',*MARKET['ids']}
        for c in MARKET['ids']:
            rows=blk[c].split(';');assert len(rows)==60 and rows[-1].startswith(day[5:7]+'/'+day[8:10]+' ')
            assert rows[-1].split()[-1]==str(MARKET['bars'][day][c]['volume'])
    db,members=simulate(tmp_path,monkeypatch,lambda i:AGENTS,days=2)
    for d in MARKET['days'][:2]:
        obs=json.loads(read(tmp_path/'raw_prompts'/'R1'/'A01'/(d+'.json'))['messages'][1]['content'])
        assert obs[history.KEY]==history.block(d)[history.KEY]

def test_e_emotion_state(tmp_path,monkeypatch):
    """E: emotion calibration reproduces emotion_spec.json; the state on day i uses only days < i; symmetric valence; neutral wording; prompts carry it."""
    import emotion,history
    c=emotion.calibrate();s=read(HERE/'emotion_spec.json')
    assert abs(c['K_V']-s['K_V'])<1e-9*s['K_V'] and abs(c['K_A']-s['K_A'])<1e-9*s['K_A'] and c['pre_days'][1]<MARKET['days'][0]
    days=MARKET['days']
    def ev(k,chg,cash=1e6,real='0'):
        out=[];eq=1e6
        for j,x in enumerate(chg):out.append(dict(day_index=j,equity_before=str(eq),equity_change=str(eq*x),equity_after=str(eq*(1+x)),realized_pnl=real));eq*=1+x
        return out,[dict(cash=str(0.0))]*len(chg)
    e1,s1=ev(0,[0.01,0.0,0.0]);e2,s2=ev(0,[-0.01,0.0,0.0])
    a=emotion.compute(e1,s1,days,3,'A03');b=emotion.compute(e2,s2,days,3,'A03')
    assert abs(a['rows'][0]['v']+b['rows'][0]['v'])<1e-12 and a['rows'][0]['V']>0>b['rows'][0]['V']   # gains and losses move valence symmetrically
    assert emotion.compute([],[],days,0,'A03')['V_int']==0==emotion.compute([],[],days,0,'A03')['A_int']
    e3,s3=ev(0,[0.01,-0.02,0.03,0.0,0.01])
    assert emotion.compute(e3[:2],s3[:2],days,2,'A03')==emotion.compute(e3[:2],s3[:2],days,2,'A03') and emotion.compute(e3,s3,days,5,'A03')['rows'][:2]==emotion.compute(e3[:2],s3[:2],days,2,'A03')['rows']  # no lookahead
    for v in range(-3,4):
        for x in range(0,7):
            txt=json.dumps(emotion.block(dict(V_int=v,A_int=x)),ensure_ascii=False)
            assert not any(w in txt for w in ('買','賣','停損','處分','偏誤','框架','趨避','應該','建議'))
    db,members=simulate(tmp_path,monkeypatch,lambda i:AGENTS,days=2)
    for k,d in enumerate(days[:2]):
        obs=json.loads(read(tmp_path/'raw_prompts'/'R1'/'A01'/(d+'.json'))['messages'][1]['content'])
        st=read(tmp_path/'emotion_states'/'R1'/'A01'/(d+'.json'));assert st['i']==k and obs[emotion.KEY]==emotion.block(st)[emotion.KEY] and obs[history.KEY]==history.block(d)[history.KEY]

def test_f_sensitivity():
    """F: multipliers come from the frozen persona scores, average to 1 (geometric), are monotone, symmetric in sign, and reduce to E at multiplier 1."""
    import emotion,math
    S=emotion.SENS;assert sorted(S)==AGENTS
    for k,t in (('g_V','loss_tolerance'),('g_A','volatility_tolerance')):
        assert abs(sum(math.log(x[k]) for x in S.values()))<1e-9
        assert all((a[k]>b[k])==(a[t]<b[t]) for a in S.values() for b in S.values())
    days=MARKET['days']
    def run(aid,x):
        ev=[dict(day_index=0,equity_before='1000000',equity_change=str(1e6*x),equity_after=str(1e6*(1+x)),realized_pnl='0')]
        return emotion.compute(ev,[dict(cash='0.0')],days,1,aid)
    low,high=run('A01',-0.01),run('A10',-0.01)
    assert low['V']<high['V']<0 and low['A']>high['A']>0 and low['rows'][0]['v']==high['rows'][0]['v']
    assert abs(low['V']/high['V']-4)<1e-9 and abs(run('A01',0.01)['V']+low['V'])<1e-12
    r=high['rows'][0];assert abs(high['V']-emotion.K_V*S['A10']['g_V']*r['v'])<1e-12 and abs(high['A']-emotion.K_A*S['A10']['g_A']*r['a'])<1e-12
    txt=json.dumps(emotion.block(low),ensure_ascii=False);assert '容忍' not in txt and '敏感' not in txt and str(S['A01']['g_V'])[:5] not in txt
