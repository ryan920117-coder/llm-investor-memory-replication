import json,sqlite3
import numpy as np
import pytest
from finmem import *
from memory_io import tables,put,scoped,embed
from decision_d2 import *
from setup_d2 import B,api
def test_source():
    cfg=read(HERE/'01_D2_V4_Experiment_Config.json')
    assert cfg['execution_id']==EXEC and cfg['B_execution_id']==B.name
    assert read(HERE/'environment_d2.json')['account']=='<SERVER_USER>'
    assert cfg['coef_sha256']==sha(B/'risk_coefficients_b_v4.json')
    assert sha(A/'shared/market_snapshot/market.json')==cfg['A']['market_sha256']
    assert read(HERE/'trading_input_from_workbook.json')=={r['agent_id']:r['agent_input'] for r in read(A/'shared/personas/agents.json')}
def test_models(tmp_path):
    cfg=read(HERE/'01_D2_V4_Experiment_Config.json');ep=cfg['endpoint']
    assert any(m['name']==cfg['A']['model'] and m['digest']==cfg['A']['digest'] for m in api(ep,'tags')['models'])
    emb=read(HERE/'configs/embedding.json')
    assert any(m['name']==emb['model'] and m['digest']==emb['digest'] for m in api(emb['endpoint'],'tags')['models'])
    db=sqlite3.connect(':memory:');tables(db);h,a,hit=embed(db,tmp_path,'我持有債券');assert not hit
    hh,b,hit=embed(db,tmp_path,'我持有債券');assert hit and h==hh and np.allclose(a,b) and np.isclose(np.linalg.norm(a),1)
@pytest.mark.parametrize('ret,expected',[(0,40),(1,60),(-1,60),(2,80),(-7,80)])
def test_importance(ret,expected):
    m=fresh('E01','event',0,'d','text',ret);assert m['base']==expected
@pytest.mark.parametrize('layer',LAYERS)
def test_decay(layer):
    m=fresh('x','event',0,'d','text');m['layer']=layer
    r=score(m,10,np.array([1.,0]),np.array([-1.,0]))
    assert r['recency']==pytest.approx(math.exp(-10/Q[layer])) and r['importance_raw']==pytest.approx(40*ALPHA[layer]**10) and r['relevancy']==0
def test_promote():
    m=fresh('E01','event',0,'d','text');v=np.array([1.])
    for day,want in [(6,'Shallow'),(7,'Intermediate'),(8,'Intermediate'),(9,'Deep')]:
        r=score(m,day,v,v);transition(m,{**r,'injected':True,'cited':True},day);assert m['layer']==want
    assert m['origin']==0 and m['entered']==9 and m['mid_refs']==2
def test_forget_and_future():
    m=fresh('E01','event',0,'z','text');v=np.array([1.])
    assert not retrieve([m],10,'a',v,{'E01':v})
    r=score(m,60,v,v);assert transition(m,r,60)=='inactive' and not m['active']
def test_window_and_ranking():
    ms=[fresh(f'E{i}','event',i,'d','text') for i in range(9)];v=np.array([1.])
    r=retrieve(ms,9,'d',v,{m['id']:v for m in ms})
    assert {x['origin'] for x in r if x['duplicate']}=={4,5,6,7,8}
    assert [x['origin'] for x in r if x['selected']]==[2,3]
@pytest.mark.parametrize('ids,want',[([],True),(['x'],True),(['x','x'],False),(['other'],False),('x',False)])
def test_ids(ids,want):assert ids_valid(ids,['x'])==want
def test_scope_rollback():
    db=sqlite3.connect(':memory:');tables(db);g=(EXP,EXEC,'A01','R1');put(db,'long_memory',g,'E01',{'test':1});db.commit()
    for other in [(EXP,EXEC,'A01','R2'),(EXP,EXEC,'A02','R1'),('B',EXEC,'A01','R1')]:assert scoped(db,'long_memory',other)==[]
    with pytest.raises(sqlite3.IntegrityError):
        with db:
            put(db,'memory_access_logs',g,'d',{});put(db,'long_memory',g,'E01',{})
    assert scoped(db,'memory_access_logs',g)==[]
def test_frozen_engine():
    engine,c,m=load_engine(A);p=read(A/'shared/personas/agents.json')[0]
    engine.test_logic(m,p);now,r,rpi=profile(p['agent_input'],{k:1 for k in DIMS},[],None)
    assert now==p['agent_input'][RISK] and rpi[1]==rpi[0] and rpi[-1] is None
    req,_=b_request(engine.make_request(p,engine.initial(p),m,0,37),p['agent_input'],now,[],p['agent_id'],'R1',m['days'][0])
    assert not any(k in enc(req) for k in ('RPI','KYC','G&L','問卷總分'))

