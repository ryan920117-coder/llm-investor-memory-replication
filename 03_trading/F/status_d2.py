import sqlite3,json,os,shutil,subprocess
from collections import Counter
from preflight import *
def show(p,name):
    if not p.is_file():print(name,'0 decisions');return
    with sqlite3.connect(p.as_uri()+'?mode=ro',uri=True) as db:
        db.execute('begin')
        counts=dict(db.execute('select run_id,count(*) from checkpoints group by run_id'))
        print(name,counts,'total',sum(counts.values()),'reflections',db.execute('select count(*) from memory_reflections').fetchone()[0])
        posts=[json.loads(r) for r, in db.execute('select record from chat_posts')]
        print('posts',len(posts),dict(Counter(r['status'] for r in posts)),'snapshots',dict(db.execute('select run_id,count(*) from chat_snapshots group by run_id')),
              'max post tokens',max([r['prompt_tokens'] for r in posts] or [0]))
        recs=[json.loads(r) for r, in db.execute('select record from chat_exposure')]
        print('messages offered',sum(len(r['offered']) for r in recs),'valid cited',sum(len(r['valid_cited']) for r in recs),'agent-days citing',sum(bool(r['valid_cited']) for r in recs),
              'chat memories',sum(bool(r['chat_memory']) for r in recs),'invalid citation days',sum(not r['citation_valid'] for r in recs),
              'max prompt tokens',max([r['prompt_tokens'] for r in recs] or [0]),'memory pops',sum(r['memory_pops'] for r in recs))
        q=[json.loads(r)['prompt_tokens'] for r, in db.execute('select record from query_embeddings')]
        print('decision prompt tokens max',max(q or [0]),'last',q[-1] if q else None,'limit',read(HERE/'01_D2_V4_Experiment_Config.json')['inference_params']['num_ctx']-768)
        print('errors',dict(db.execute('select type,count(*) from error_logs group by type')))
        print('addenda',sum(1 for r, in db.execute('select record from memory_reflections') if json.loads(r).get('addendum')))
        print('last checkpoint',db.execute('select agent_id,run_id,trade_date,day_index,utc from checkpoints order by utc desc limit 1').fetchone())
        for r in posts[-3:]:print('  post',r['trade_date'],r['status'],r['message'])
print(read(HERE/'configs/group.json')['group'],EXP,EXEC)
for f in ('reports/full_memory_probe_result.json','reports/context_incompatible.json'):
    if (HERE/f).exists():print(f,(HERE/f).read_text('utf8')[:400])
show(HERE/'tests/pilot_chat/database/D2_V4.sqlite3','Pilot /300')
show(DB,'Formal /4500 reflections /450')
print('API errors',len(list(HERE.glob('raw_*/**/*.error.json')))+len(list((HERE/'tests').glob('**/*.error.json'))))
print('workflow procs',subprocess.run("pgrep -af '[w]orkflow_d2.py'",shell=True,capture_output=True,text=True).stdout.strip() or 'none')
print('disk GiB free',shutil.disk_usage(HERE).free//2**30)
from gpu_d import measure
print('GPU',measure())
