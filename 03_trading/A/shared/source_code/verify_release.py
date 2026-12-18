"""Read-only release verification. Run with Python 3.10+ from any location."""
import csv, hashlib, io, json, sys, zipfile
from pathlib import Path
from collections import Counter
csv.field_size_limit(100000000)
def digest(data):return hashlib.sha256(data).hexdigest()
def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def verify(root):
    root=Path(root).resolve()
    a=root/'experiments/A_NoMemory'
    backup=a/'database_backup'
    inventory=rows(root/'A_Group_File_Manifest.csv')
    entries={z['path']:z for z in inventory}
    assert len(entries)==len(inventory)
    sums=dict((p,h) for h,p in (line.split('  ',1) for line in (root/'A_Group_SHA256SUMS.txt').read_text('utf8').splitlines()))
    assert set(sums)==set(entries)|{'A_Group_File_Manifest.csv'}
    files={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and p!=root/'.transfer-in-progress'}
    assert files-{'A_Group_Server_Verification.json'}==set(sums)|{'A_Group_SHA256SUMS.txt'}
    exp='ETFMEM_V2_A_NOMEMORY_QWEN38_Q8'
    rcounts={};data={}
    for t in ['experiment_config','experiment_agents','market_snapshot_manifest','simulation_runs','daily_decisions','transactions','portfolio_daily','error_logs']:
        r=rows(a/'csv'/('A_group_'+t+'.csv'));assert all(z['experiment_id']==exp for z in r)
        data[t]=r;rcounts[t]=len(r)
    restored=json.loads((backup/'restore_verification.json').read_text('utf8'))
    assert rcounts==restored['table_rows'] and restored['result']=='PASS'
    assert (backup/'A_group_results.dump').open('rb').read(5)==b'PGDMP'
    assert (backup/'A_group_dump_toc.txt').read_text('utf8').count('TABLE DATA research_sim_v2')==8
    cfg=json.loads(data['experiment_config'][0]['config'])
    people={p['agent_id']:json.loads(p['profile']) for p in data['experiment_agents']}
    seeds={r['run_id']:int(r['seed']) for r in data['simulation_runs'] if r['phase']=='formal'}
    assert seeds=={'R1':37,'R2':38,'R3':39} and len(people)==25 and len(cfg['decision_dates'])==60
    key=lambda r:(r['run_id'],r['agent_id'],int(r['day_index']))
    keys={(run,agent,i) for run in seeds for agent in people for i in range(60)}
    decisions={key(r):r for r in data['daily_decisions']}
    assert all(len(data[t])==len(keys) and {key(r) for r in data[t]}==keys for t in ('daily_decisions','transactions','portfolio_daily'))
    sources=0;packets=0;json_n=0;ndjson_n=0;csv_n=0;xlsx_n=0;size=0
    for name in sorted(files-{'A_Group_Server_Verification.json'}):
        p=root/name;b=p.read_bytes();size+=len(b)
        if name in sums: assert digest(b)==sums[name],name
        if name in entries:assert int(entries[name]['bytes'])==len(b) and sums[name]==entries[name]['sha256'],name
        if p.suffix=='.csv':
            reader=csv.reader(io.StringIO(b.decode('utf-8-sig'),newline=''))
            header=next(reader)
            for row in reader:assert len(row)==len(header),name
            csv_n+=1
        elif p.suffix=='.xlsx':
            with zipfile.ZipFile(io.BytesIO(b)) as z:assert z.testzip() is None and 'xl/workbook.xml' in z.namelist()
            xlsx_n+=1
        elif p.suffix in ('.ndjson','.jsonl'):
            for line in b.splitlines():
                if line.strip():json.loads(line)
            ndjson_n+=1
        elif p.suffix=='.json':
            obj=json.loads(b);json_n+=1
            if '/raw_prompts/' in name or '/raw_responses/' in name:
                run,agent=p.parts[-3:-1];i=int(p.name.split('.')[0]);r=decisions[run,agent,i]
                req=json.loads(r['request'])
                if '/raw_prompts/' in name:
                    assert obj==req and req['options']['seed']==seeds[run] and len(req['messages'])==2
                    assert json.loads(req['messages'][1]['content'])['人格']==people[agent]['agent_input']
                    sources+=1
                else:
                    assert obj['request']==req and obj['response_raw']==r['response_raw'] and obj['model_digest']==cfg['digest']
                    assert json.loads(obj['response_raw'])['done'] is True
                    packets+=1
                assert r['decision_date']==cfg['decision_dates'][i] and r['fill_date']==cfg['execution_dates'][i]
    assert sources==packets==len(keys)==4500
    for folder in ('B_PartialMemory','C_FinMem','D_FinMem_Social'):
        p=root/'experiments'/folder;assert p.is_dir() and not list(p.iterdir())
    assert digest((root/'shared/market_snapshot/market.json').read_bytes())==cfg['market_sha256']
    assert digest((root/'shared/personas'/Path(cfg['persona_source'].replace('\\','/')).name).read_bytes())==cfg['roster_sha256']
    actions=Counter(json.loads(r['decision'])['action'] for r in decisions.values())
    executions=[json.loads(r['execution']) for r in data['transactions']]
    return dict(verified_files=len(files-{'A_Group_Server_Verification.json'}),verified_bytes=size,
        checksum_manifest_sha256=digest((root/'A_Group_SHA256SUMS.txt').read_bytes()),
        table_rows=rcounts,actions=dict(actions),execution=dict(Counter(x['status'] for x in executions)),
        odd_lot_fills=sum(x['odd_shares']>0 for x in executions),formal_agent_days=len(keys),prompt_files=sources,
        response_files=packets,parsed_json=json_n,parsed_ndjson=ndjson_n,parsed_csv=csv_n,validated_xlsx=xlsx_n)
if __name__=='__main__':print(json.dumps(verify(Path(sys.argv[1])),ensure_ascii=False,indent=2))

