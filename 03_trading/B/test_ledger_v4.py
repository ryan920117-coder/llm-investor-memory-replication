import json,pytest
from decimal import Decimal
from preflight import *
from frozen_engine import load_engine
from calibration_v4 import ROSTER
from trading_v4 import exposure
from analyze_risk_exposure import MarketRisk
import pandas as pd
@pytest.fixture(scope='module')
def fixture():
    eng,c,m=load_engine(A);p=ROSTER['A03'];s={**eng.initial(p),'initial_cash':p['initial_cash']}
    model=MarketRisk(pd.read_csv(HERE/'adjusted_prices.csv',dtype={'symbol':str,'date':str}))
    return eng,m,s,model
@pytest.mark.parametrize('action,sym,n,want',[('HOLD',None,0,'HOLD'),('BUY','006208',1,'FILLED'),('BUY','006208',9,'FILLED'),('BUY','00719B',100,'FILLED'),('SELL','006208',1,'REJECTED'),('BUY','2330',10000,'REJECTED')])
def test_execution_exposure(fixture,action,sym,n,want):
    engine,m,s,model=fixture
    order=dict(action=action,symbol=sym,quantity=n,reason='測試',confidence=0.5)
    a,ex,val=engine.settle(s,order,None,m,0)
    assert ex['status']==want
    e,t=exposure(model,m,*m['days'][:2],a,ex,val,order,0.)
    assert e[0] is not None and t[0] is not None
    if want=='FILLED':
        assert ex['odd_shares']==n and Decimal(ex['commission'])>=1 and t[0]>0
    else:assert t[0]==0 and e[0]==0
def test_no_repeat_dividends(fixture):
    e,m,s,model=fixture;e.test_logic(m,ROSTER['A03'])
def test_no_mutation_of_controls(fixture):
    e,m,s,model=fixture;before=enc(ROSTER)
    from trading_v4 import profile,request
    p=ROSTER['A03'];now,_,_=profile(p['agent_input'],{k:1. for k in DIMS},[dict(equity_before='100',equity_after='106')],None)
    orig=e.make_request(p,s,m,0,37);f,_=request(orig,p['agent_input'],now,[],'A03','R1',m['days'][0])
    assert before==enc(ROSTER);assert json.loads(f['messages'][1]['content'])['人格'][RISK]==now

