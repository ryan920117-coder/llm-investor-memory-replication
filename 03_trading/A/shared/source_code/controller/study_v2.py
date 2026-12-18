import json,time
from market_v2 import *

def main(db):
    rows,source=roster()
    tag=next(m for m in json.loads(api('tags'))['models'] if m['name']==MODEL)
    show=json.loads(api('show',{'model':MODEL}))['details']
    assert tag['digest']==DIGEST and show['quantization_level']=='Q8_0' and show['parameter_size']=='27.3B'
    market=capture(db)
    archive=ROOT/'frozen'
    seal(archive/'market.json',market)
    seal(archive/'agents.json',rows)
    config=dict(experiment_id=EXP,database=market['session']['db'],schema=PG,model=MODEL,endpoint=ENDPOINT,digest=DIGEST,model_details=show,
        params=dict(temperature=0.2,num_ctx=4096,num_predict=384),think=False,stream=False,seeds=[37,38,39],condition='A No-Memory',
        fees=BASE,symbols=CODES,decision_dates=market['days'][:-1],execution_dates=market['days'][1:],start_positions={},persona_source=str(source),
        roster_sha256=sha(source.read_bytes()),market_sha256=sha((archive/'market.json').read_bytes()),
        price_basis='PostgreSQL adjusted OHLC verified against pre-existing frozen window; nominal TEJ ETF and TWSE stock OHLC for execution and valuation; explicit dividend entitlements')
    seal(ROOT/'01_Experiment_Config.json',config)
    print('Frozen real market and participant manifests',len(market['days']),len(rows),flush=True)
    while not (WORK/'etf_ledger.ready').exists():time.sleep(1)
    from daily_v2 import run_study
    run_study(db,config,market,rows)
