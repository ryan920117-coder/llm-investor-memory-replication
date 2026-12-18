import csv
import json
import hashlib
import math
import sqlite3
from collections import Counter
from pathlib import Path
from preflight import A, DB, DIMS, EXEC, EXP, HERE, read, sha, write

def inspect():
    cfg=read(HERE/'01_B_V4_Experiment_Config.json')
    frozen=read(HERE/'configs/formal_freeze.json')
    assert all(sha(HERE/path)==digest for path,digest in frozen.items())
    coef=read(HERE/'risk_coefficients_b_v4.json')
    assert coef==read(HERE/'06_Risk_Coefficients_V4.json')
    assert coef['execution_id']==EXEC and coef['calibration_sha256']==sha(HERE/'calibration/raw.csv')
    pilot=HERE/'tests/seven_days'
    db=sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True)
    check=sqlite3.connect((pilot/'database/B_V4.sqlite3').as_uri()+'?mode=ro',uri=True)
    db.row_factory=check.row_factory=sqlite3.Row
    try:
        for c in (db,check):
            c.execute('pragma query_only=on')
            c.execute('begin')
        rows=list(db.execute('select * from risk_calibration_multidimensional'))
        design={tuple(v) for v in read(HERE/'calibration/design.json')}
        assert len(design)==len(rows)==375
        values={}
        for r in rows:
            k=(r['agent_id'],r['scenario_id'],r['scenario_return'],r['repeat_id'],r['seed'])
            assert k in design and r['experiment_id']==EXP and r['execution_id']==EXEC
            design.remove(k)
            pkt=read(HERE/r['raw_path'])
            response=json.loads(pkt['response_raw'])
            scores=json.loads(response['message']['content'])
            assert scores==json.loads(r['scores']) and pkt['digest']==cfg['A']['digest']
            values.setdefault((r['agent_id'],r['scenario_return']),[]).append(scores)
        assert not design and all(len(v)==3 for v in values.values())
        slopes={}
        for d in DIMS:
            means={k:sum(s[d] for s in v)/3 for k,v in values.items()}
            beta=sum(r*(y-means[a,0]) for (a,r),y in means.items() if r)/sum(r*r for a,r in means if r)
            assert math.isclose(beta,coef['results'][d]['beta'],abs_tol=1e-10)
            slopes[d]={'beta':beta,'ci95':coef['results'][d]['ci95_cluster_t']}
        records=list(check.execute('select * from daily_decisions order by agent_id,day_index'))
        assert len(records)==21
        days=read(A/'shared/market_snapshot/market.json')['days'];agents={'A01','A03','A05'}
        firsts={};contexts=[]
        for r in records:
            a,i=r['agent_id'],r['day_index']
            assert r['execution_id']==EXEC and r['experiment_id']==EXP+'_PILOT' and r['run_id']=='PILOT' and a in agents and r['trade_date']==days[i]
            request=json.loads(r['request']);ob=json.loads(request['messages'][1]['content'])
            memory=ob.pop('最近五個交易日的個人經驗')
            assert [m['decision_date'] for m in memory]==days[max(0,i-5):i]
            assert all(m['fill_date']<=days[i] for m in memory)
            assert json.loads(r['decision'])['action'] in ('BUY','HOLD','SELL')
            assert all(k not in r['request'] for k in ('RPI','KYC','G&L','問卷總分'))
            assert read(pilot/'raw_prompts/PILOT'/a/(days[i]+'.json'))==request
            packet=read(pilot/'raw_responses/PILOT'/a/(days[i]+'.json'))
            assert packet['response_raw']==r['response_raw']
            counts=json.loads(r['response_raw'])
            contexts.append(counts['prompt_eval_count'])
            if i==0:firsts[a]=(request,ob)
        assert set(firsts)==agents
        compared=set()
        with (A/'experiments/A_NoMemory/csv/A_group_daily_decisions.csv').open(encoding='utf-8-sig',newline='') as f:
            for row in csv.DictReader(f):
                a=row['agent_id']
                if row['run_id']=='R1' and a in agents and row['decision_date']==days[0]:
                    rq,ob=firsts[a];ar=json.loads(row['request'])
                    assert json.loads(ar['messages'][1]['content'])==ob
                    assert rq['messages'][0]['content'].startswith(ar['messages'][0]['content'])
                    assert all(v==rq[k] for k,v in ar.items() if k!='messages')
                    compared.add(a)
        assert compared==agents
        assert max(contexts)<cfg['A']['params']['num_ctx']-cfg['A']['params']['num_predict']
        assert check.execute('select count(*) from daily_rpi where (day_index=0 and previous_rpi is null and delta_daily is null and current_rpi=baseline_rpi) or (day_index>0 and previous_rpi is not null)').fetchone()[0]==21
        assert check.execute('select count(*) from portfolio_risk_exposure where risk_annual_pct is not null').fetchone()[0]==21
        counts=dict(db.execute('select run_id,count(*) from checkpoints group by run_id'))
        errors=dict(db.execute('select type,count(*) from error_logs group by type'))
        result=dict(experiment_id=EXP,execution_id=EXEC,verified_frozen_file_hashes=len(frozen),model=cfg['A']['model'],digest=cfg['A']['digest'],calibration=375,score_observations=1125,betas=slopes,pilot=21,verified_A_day1=sorted(compared),memory_lengths=[0,1,2,3,4,5,5],max_pilot_prompt_tokens=max(contexts),formal_runs=counts,errors=errors)
        write(HERE/'reports/pretrade_verification.json',result)
        print('PRETRADE PASS',counts,errors,flush=True)
        for k,v in slopes.items():print(k,round(v['beta'],6),[round(n,6) for n in v['ci95']],flush=True)
    finally:db.close();check.close()

