import hashlib,json,os,sqlite3
from pathlib import Path
from contextlib import closing
import numpy as np
import pandas as pd
import pytest
from analyze_rpi import ROOT,KEY,TARGET,DIMS,baseline,daily,statistics,directions,consistency,period
from analyze_risk_exposure import MarketRisk,load_accounts,exposure
from generate_rpi_reports import sql_inputs

@pytest.fixture(scope='module')
def archive():return Path(os.environ['RPI_A_ARCHIVE'])
@pytest.fixture(scope='module')
def roster(archive):return baseline(archive)
def sample(roster,n=60):
    b=roster.iloc[0]
    return pd.DataFrame([dict(Agent_ID=b.Agent_ID,Run=r,Day=i,date=str(i),experiment_id=TARGET,**{'dynamic_'+d:b['Baseline_'+d.title()]+(0 if i==1 else offset) for d in DIMS}) for r,offset in [('R1',.5),('R2',0)] for i in range(1,n+1)])
def test_baseline(roster,archive):
    p=json.loads((archive/'shared/personas/agents.json').read_bytes())
    for agent,(_,r) in zip(p,roster.iterrows()):
        s=agent['agent_input']['風險特質控制值（1 至 5 分）']
        assert r.Baseline_RPI==(s['報酬追求程度']+s['短期波動容忍度']+s['損失容忍度'])/3
    assert len(roster)==25
def test_daily_and_separate_runs(roster):
    f=daily(sample(roster,5),roster)
    assert f.iloc[1].RPI_daily==f.iloc[1].Baseline_RPI+.5
    assert f[f.Day==1].RPI_delta_daily.isna().all()
    assert f[f.Run=='R2'].RPI_delta_baseline.eq(0).all()
def test_day1_dimension(roster):
    f=sample(roster,2);f.loc[0,'dynamic_loss_tolerance']+=.3
    with pytest.raises(ValueError):daily(f,roster)
def test_out_of_range(roster):
    f=sample(roster,2);f.loc[1,'dynamic_return_seeking']=5.2
    with pytest.raises(ValueError):daily(f,roster)
def test_gaps(roster):
    f=sample(roster,6).drop(2);f.loc[1,'dynamic_return_seeking']=np.nan
    z=daily(f,roster).query("Run=='R1'").set_index('Day')
    assert np.isnan(z.loc[2,'RPI_daily']) and np.isnan(z.loc[4,'RPI_delta_daily']) and 3 not in z.index
def test_window_boundaries():
    assert [period(i) for i in (1,20,21,40,41,60)]==['early','early','middle','middle','late','late']
def test_thresholds():
    assert [directions(v,.25) for v in (-.25,-.249,0,.249,.25)]==['降低','穩定','穩定','穩定','提高']
    assert consistency(['提高','降低','穩定'])=='不穩定或方向不一致'
def test_trend(roster):
    f=daily(sample(roster),roster);s,h=statistics(f)
    assert s.loc[s.Run.eq('R1'),'Delta_RPI'].iat[0]==pytest.approx(.025)
    assert s.loc[s.Run.eq('R1'),'Delta_RPI_baseline'].iat[0]==pytest.approx(.5)
    assert h.loc[h.Run.eq('R2'),'slope'].iat[0]==0
def test_empty_cash():
    p=pd.DataFrame({'date':['2020-01-01'],'symbol':['s'],'adjusted_close':[1]})
    assert MarketRisk(p).risk({},'2020-01-01')==0
def test_no_future_data():
    dates=pd.date_range('2001-01-01',periods=66).strftime('%Y-%m-%d');p=pd.DataFrame({'date':dates,'symbol':'s','adjusted_close':10+np.sin(np.arange(66))})
    q=p.copy();q.loc[q.date>dates[60],'adjusted_close']=10000
    assert MarketRisk(p).risk({'s':1},dates[60])==MarketRisk(q).risk({'s':1},dates[60])
    assert np.isnan(MarketRisk(p).risk({'s':1},dates[59]))
def test_common_method_hold_and_readonly(archive):
    path=archive/'experiments/A_NoMemory/csv/A_group_portfolio_daily.csv'
    old=hashlib.sha256(path.read_bytes()).digest()
    a=load_accounts(archive).query("agent_id=='A01' and run_id=='R1'").copy()
    m=json.loads((archive/'shared/market_snapshot/market.json').read_bytes());p=pd.read_csv(ROOT/'adjusted_prices.csv',dtype={'symbol':str})
    a1,tx=exposure(a,m,p,'A');b1,tx2=exposure(a,m,p,'B')
    pd.testing.assert_series_equal(a1.risk_annual_pct,b1.risk_annual_pct)
    assert tx.loc[tx.action=='HOLD','trade_induced_pp'].eq(0).all()
    assert hashlib.sha256(path.read_bytes()).digest()==old
def test_reject_wrong_database(tmp_path):
    f=tmp_path/'test.sqlite';c=sqlite3.connect(f);c.execute('create table experiment_config(experiment_id text)');c.execute("insert into experiment_config values ('V2')");c.commit();c.close()
    h=hashlib.sha256(f.read_bytes()).digest()
    with pytest.raises(ValueError):sql_inputs(f)
    assert hashlib.sha256(f.read_bytes()).digest()==h

