import os,platform,shutil,sqlite3,subprocess,json,collections,csv
from pathlib import Path
from preflight import *
from calibration_v4 import CFG,ROSTER
def main():
    root=A.parent
    input_file=HERE/'SinoPac_25_Agent_Personas_V3.xlsx'
    import openpyxl
    workbook=openpyxl.load_workbook(input_file,read_only=True,data_only=True)
    verify=workbook['風險特質控制值']
    rows=list(verify.values)
    found={}
    for line in rows:
        aid=next((v for v in line if v in ROSTER),None)
        if aid is not None:
            hdr=rows[3];lookup=dict(zip(hdr,line));traits=ROSTER[aid]['agent_input'][RISK]
            assert all(lookup.get(k)==v for k,v in traits.items());found[aid]=len(traits)
    assert len(found)==25
    inspections={}
    for name in ('SinoPac_Financial_Research','finance-agents','investment_agents','investment-agents','market_lab'):
        d=Path.home()/name;inspections[str(d)]={'exists':d.is_dir()}
    processes=[]
    for path in Path('/proc').glob('[0-9]*'):
        try:
            if path.stat().st_uid!=os.getuid():continue
            comm=(path/'comm').read_text().strip()
            if comm in ('python','python3','ollama','tmux','postgres'):
                processes.append({'pid':int(path.name),'name':comm,'cwd':str((path/'cwd').resolve())})
        except OSError:pass
    summary={}
    for r in ('simulation_runs','portfolio_daily','transactions'):
        path=A/f'experiments/A_NoMemory/csv/A_group_{r}.csv'
        with path.open(encoding='utf-8-sig',newline='') as f:
            tally=collections.Counter()
            for row in csv.DictReader(f):
                assert row['experiment_id']==CFG['experiment_id'];tally[row['run_id']]+=1
        summary[r]=dict(tally)
    snapshot=read(A/'shared/market_snapshot/market.json')
    assert len(snapshot['days'])>=61 and len(CFG['symbols'])==14 and set(CFG['symbols'])==set(snapshot['instruments'])
    proc=subprocess.run(['ollama','--version'],capture_output=True,text=True,timeout=20)
    record=dict(host=platform.node(),system=platform.platform(),sqlite=sqlite3.sqlite_version,archive=str(A),A_id=CFG['experiment_id'],A_counts=summary,excel_sha256=sha(input_file),verified_excel_risk_controls=sum(found.values()),dated_market_sha256=sha(A/'shared/market_snapshot/market.json'),common_symbols=CFG['symbols'],decision_dates=snapshot['days'][:60],end_fill_date=snapshot['days'][60],model=read(HERE/'configs/verified_model.json'),directories=inspections,experiment_directories=[p.name for p in (root/'experiments').iterdir() if p.is_dir()],own_processes=processes,ollama_version=proc.stdout.strip(),root_writable=os.access(HERE,os.W_OK),disk_available=shutil.disk_usage(HERE).free,python=platform.python_version(),tmux=shutil.which('tmux'),memory=Path('/proc/meminfo').read_text().splitlines()[0])
    write(HERE/'configs/server_and_sources_audit.json',record)
    print('Verified',len(found),'agents,',sum(found.values()),'original controls;',summary,flush=True)
if __name__=='__main__':main()

