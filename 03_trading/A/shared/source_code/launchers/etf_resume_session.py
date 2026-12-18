from pathlib import Path
import sys
import time
import json
from alpha_session import connection

work=Path(__file__).resolve().parent
root=work.parent/'outputs/research_outputs/ETFMEM_V2_A_NOMEMORY_QWEN38_Q8'
sys.path.insert(0,str(root/'controller'))
if __name__=='__main__':
    with connection() as db:
        summary=db.execute("""select d.run_id,count(*) as decisions,count(p.day_index) as portfolios,
        count(t.day_index) as transactions from research_sim_v2.daily_decisions d
        left join research_sim_v2.portfolio_daily p using(experiment_id,run_id,agent_id,day_index)
        left join research_sim_v2.transactions t using(experiment_id,run_id,agent_id,day_index)
        where d.experiment_id=%s group by 1 order by 1""",(root.name,)).fetchall()
        assert all(r['decisions']==r['portfolios']==r['transactions'] for r in summary)
        (work/'etf_resume_db_counts.json').write_text(json.dumps(summary),encoding='utf8')
        print('PostgreSQL',summary,flush=True)
        while not (work/'etf_io_fix.ready').exists():time.sleep(1)
        import market_v2 as m
        for filename,digest in m.read(root/'frozen/implementation.json').items():
            assert m.sha(Path(filename).read_bytes())==digest,filename
        config=m.read(root/'01_Experiment_Config.json')
        snapshot=root/'frozen/market.json'
        assert m.sha(snapshot.read_bytes())==config['market_sha256']
        agents=m.read(root/'frozen/agents.json')
        assert all(m.sha(m.enc(p['agent_input']).encode())==p['input_sha256'] for p in agents)
        assert any(x['name']==m.MODEL and x['digest']==m.DIGEST for x in json.loads(m.api('tags'))['models'])
        from daily_v2 import run_study
        run_study(db,config,m.read(snapshot),agents)
