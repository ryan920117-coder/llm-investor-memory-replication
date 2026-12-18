from copy import deepcopy
import hashlib,json,sqlite3
import pytest
from calibration_v4 import ROSTER,CFG,request as calibration_request
from preflight import *
from trading_v4 import profile,request,register,DAILY
from frozen_engine import load_engine
P=ROSTER['A01']['agent_input']
BETA={k:v for k,v in zip(DIMS,(0.5,-0.2,0.))}
def events(end):
    return [dict(equity_before='100',equity_after=str(end))]
@pytest.mark.parametrize('end,effective',[(100,0),(102,2),(98,-2),(120,5),(80,-5)])
def test_update(end,effective):
    now,state,rpi=profile(P,BETA,events(end),2)
    assert state['effective_return_5d']==pytest.approx(effective)
    assert now[DIMS['return_seeking']]==min(5,max(1,P[RISK][DIMS['return_seeking']]+0.5*effective))
    assert all(now[k]==v for k,v in P[RISK].items() if k not in DIMS.values())
    assert all(1<=v<=5 for v in now.values())
    assert rpi[1]==pytest.approx(sum(now[k] for k in DIMS.values())/3)
    assert rpi[-1]==rpi[1]-2
def test_day_one():
    now,state,rpi=profile(P,BETA,[],None)
    assert now==P[RISK] and rpi[0]==rpi[1] and rpi[2] is None and rpi[-1] is None
def test_invalid_window():
    with pytest.raises(ValueError):profile(P,BETA,events(100)*6,None)
    with pytest.raises(ValueError):profile(P,BETA,events(102)+events(100),None)
def test_source_model():
    assert all(p['input_sha256']==hashlib.sha256(enc(p['agent_input']).encode()).hexdigest() and len(p['agent_input'][RISK])==8 for p in ROSTER.values())
    assert read(HERE/'configs/verified_model.json')['digest']==CFG['digest']
    assert sha(A/'shared/market_snapshot/market.json')==CFG['market_sha256']
    for a,p in ROSTER.items():
        assert p['agent_input']==read(HERE/'trading_input_from_workbook.json')[a]
        assert p['initial_cash']==p['agent_input']['人物與財務背景']['可投資金融資產']
def test_calibration_blind():
    for a in ROSTER:
        o=json.loads(calibration_request(a,2,701)['messages'][1]['content'])
        assert len(o['固定控制值'])==5 and not set(DIMS.values()).intersection(o['固定控制值'])
        assert o['人物與財務背景']==ROSTER[a]['agent_input']['人物與財務背景']
def test_common_prompt_and_engine():
    engine,c,m=load_engine(A);engine.test_logic(m,ROSTER['A01'])
    a=ROSTER['A01'];orig=engine.make_request(a,{**engine.initial(a),'initial_cash':a['initial_cash']},m,0,37)
    req,mem=request(orig,P,P[RISK],[],'A01','R1',m['days'][0])
    ob=json.loads(req['messages'][1]['content']);assert ob.pop('最近五個交易日的個人經驗')==[]
    assert ob==json.loads(orig['messages'][1]['content'])
    assert all(k not in enc(req) for k in ('RPI','G&L','KYC','問卷總分'))
    assert req['options']==orig['options'] and req['format']==orig['format']
@pytest.mark.parametrize('override',[{'agent_id':'A02'},{'run_id':'R2'},{'execution_id':'A'},{'fill_date':'9999-01-01'}])
def test_isolation(override):
    fake=dict(agent_id='A01',run_id='R1',execution_id=EXEC,fill_date='2025-01-01',decision_date='2024-12-31')
    fake.update(override);day='2026-01-01';req={'messages':[{'content':''},{'content':enc({'人格':P,'決策日':day})}]}
    with pytest.raises(ValueError):request(req,P,P[RISK],[fake],'A01','R1',day)
def test_atomic_checkpoint():
    db=sqlite3.connect(':memory:');register(db,EXP,{},[])
    key=(EXP,EXEC,'A01','R1','2026-12-01',0)
    with pytest.raises(sqlite3.IntegrityError):
        with db:
            db.execute('insert into daily_rpi values(?,?,?,?,?,?,?,?,?,?,?)',(*key,1,1,None,0,None))
            for _ in range(2):db.execute('insert into checkpoints values(?,?,?,?,?,?,?)',(*key,'now'))
    assert not db.execute('select * from daily_rpi').fetchall()

