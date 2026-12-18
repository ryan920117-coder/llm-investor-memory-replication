"""Query the last committed checkpoint, or resume the same experiment."""
import argparse
from getpass import getpass
import psycopg
from psycopg.rows import dict_row
from market_v2 import *

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['status','resume'])
    a=parser.parse_args()
    if a.action=='status':
        for name in ('pilot_progress.json','progress.json','final_counts.json'):
            if (ROOT/name).exists():print(name,enc(read(ROOT/name)))
        return
    ref=read(ROOT/'frozen/implementation.json')
    for filename,digest in ref.items():
        if sha(Path(filename).read_bytes())!=digest:raise ValueError('Implementation changed: '+filename)
    cfg=read(ROOT/'01_Experiment_Config.json')
    market_path=ROOT/'frozen/market.json'
    assert sha(market_path.read_bytes())==cfg['market_sha256']
    participants=read(ROOT/'frozen/agents.json')
    assert all(sha(enc(p['agent_input']).encode())==p['input_sha256'] for p in participants)
    assert any(x['name']==MODEL and x['digest']==DIGEST for x in json.loads(api('tags'))['models'])
    opts=dict(host='127.0.0.1',port=5432,dbname='alpha',user='postgres',connect_timeout=8,autocommit=True,row_factory=dict_row)
    try:db=psycopg.connect(**opts)
    except psycopg.OperationalError as exc:
        if 'no password supplied' not in str(exc):raise
        db=psycopg.connect(**opts,password=getpass('Local PostgreSQL password: '))
    from daily_v2 import run_study
    try:
        with db:run_study(db,cfg,read(market_path),participants)
    except AssertionError:
        print('Check the active controller and database checkpoints before resuming.')
        raise
if __name__=='__main__':main()
