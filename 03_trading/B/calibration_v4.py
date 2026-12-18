"""Independent three-dimensional V4 calibration, resumable by execution and design key."""
import csv,fcntl,hashlib,json,random,sqlite3,statistics,sys,time
from datetime import datetime,timezone
from pathlib import Path
from urllib.request import Request,urlopen
from preflight import *
from gpu_probe import measure
from pinned_service import serve,device
CFG=read(A/'shared/configs/01_Experiment_Config.json')
ROSTER={p['agent_id']:p for p in read(A/'shared/personas/agents.json')}
SEEDS=(701,702,703)
SCENARIOS=(-5,-2,0,2,5)
def stamp():return datetime.now(timezone.utc).isoformat()
def endpoint():
    cfg=read(HERE/'configs/pinned_endpoint.json')
    proc=Path('/proc')/str(cfg['pid'])
    assert cfg['gpu_uuid']==device() and cfg['digest']==CFG['digest']
    assert ('CUDA_VISIBLE_DEVICES='+cfg['gpu_uuid']).encode() in (proc/'environ').read_bytes().split(b'\0')
    assert cfg['endpoint'] in ('http://127.0.0.1:11538','http://127.0.0.1:11548')
    return cfg['endpoint']
def api(path,body=None):
    req=Request(endpoint()+'/api/'+path,data=enc(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
    with urlopen(req,timeout=90) as res:return json.load(res)
def ready():
    old=A.parent/'experiments/B_PartialMemory/configs/pinned_endpoint.json'
    reuse=False
    if old.is_file():
        cfg=read(old)
        proc=Path('/proc')/str(cfg['pid'])
        if proc.exists() and (proc/'comm').read_text().strip()=='ollama' and cfg['gpu_uuid']==device():
            env=(proc/'environ').read_bytes().split(b'\0')
            reuse=('CUDA_VISIBLE_DEVICES='+cfg['gpu_uuid']).encode() in env and b'OLLAMA_HOST=127.0.0.1:11538' in env
    if reuse:write(HERE/'configs/pinned_endpoint.json',cfg)
    else:serve()
    assert any(x['name']==CFG['model'] and x['digest']==CFG['digest'] for x in api('tags')['models'])
    show=api('show',{'model':CFG['model']})['details']
    assert show['quantization_level']=='Q8_0' and show['parameter_size']==CFG['model_details']['parameter_size']
    loaded=api('ps')['models']
    assert all(x['digest']==CFG['digest'] for x in loaded)
    free=measure()[1]
    if not loaded and free['used_MiB']>2048:raise RuntimeError('GPU 1 already occupied '+str(free))
    write(HERE/'configs/verified_model.json',dict(model=CFG['model'],digest=CFG['digest'],details=show,endpoint=endpoint(),capacity=free,utc=stamp()))
def getpacket(path,req):
    request_path=path.with_suffix('.request.json')
    if request_path.exists():assert read(request_path)==req
    else:write(request_path,req)
    if path.exists():
        packet=read(path)
        assert packet['request']==req and packet['digest']==CFG['digest'] and packet['execution_id']==EXEC
        return packet
    for attempt in range(1,4):
        start=stamp()
        t=time.monotonic()
        try:
            with urlopen(Request(endpoint()+'/api/chat',data=enc(req).encode(),headers={'Content-Type':'application/json'}),timeout=600) as r:wire=r.read().decode()
        except OSError as err:
            write(path.with_suffix('.'+str(time.time_ns())+'.error.json'),dict(utc=start,attempt=attempt,error=str(err)))
            if attempt==3:raise
            time.sleep(4*attempt)
            continue
        packet=dict(request=req,response_raw=wire,digest=CFG['digest'],execution_id=EXEC,started=start,ended=stamp(),elapsed=time.monotonic()-t)
        write(path,packet)
        return packet
def request(aid,ret,seed):
    p=ROSTER[aid]['agent_input']
    properties={d:dict(type='number',minimum=1,maximum=5,multipleOf=0.1) for d in DIMS}
    properties.update({d+'_reason':dict(type='string',minLength=1) for d in DIMS})
    obs={'人物與財務背景':p['人物與財務背景'],'固定控制值':{k:v for k,v in p[RISK].items() if k not in DIMS.values()},
         '假設研究情境':f'假設可投資金融資產中有新台幣一千元放在分散、無槓桿的股票與債券組合。未動用生活費或緊急預備金，期限、家庭責任、流動性需求及商品風險維持原設定。該組合過去五個交易日累積報酬為 {ret:+d}%。這是獨立假設，不是你的實際交易。若這個部位與你的限制有衝突，請在理由中說明。',
         '題目':'請分別評估情境之後你當下的報酬追求程度、短期價格波動容忍度、以及對整體投資資產帳面損失的容忍度。損失容忍評分針對整體帳面虧損，不推定永久虧損接受度。每項1至5分（很低、較低、中等、較高、很高），允許一位小數，每項附一個簡短的繁體中文理由。'}
    return dict(model=CFG['model'],think=False,stream=False,format=dict(type='object',properties=properties,required=list(properties),additionalProperties=False),options={**CFG['params'],'seed':seed},messages=[dict(role='system',content='你是一名合成投資人，請依自己的財務條件與偏好獨立作答，僅輸出指定 JSON。'),dict(role='user',content=enc(obs))])
def baseline():
    people=read(HERE/'trading_input_from_workbook.json')
    assert len(people)==25 and sha(HERE/'SinoPac_25_Agent_Personas_V3.xlsx')=='d0aac3053714d8503302498745664c815b7db5a43c1332a0e324274119066071'
    rows=[]
    for aid,p in ROSTER.items():
        assert people[aid]==p['agent_input'] and hashlib.sha256(enc(people[aid]).encode()).hexdigest()==p['input_sha256']
        traits=people[aid][RISK]
        assert len(traits)==8 and len(people[aid]['人物與財務背景'])==17
        rows.append(dict(agent_id=aid,age_group=p['年齡組代碼'],PR='PR'+p['控制碼'][1:],**traits,baseline_rpi=statistics.mean(traits[k] for k in DIMS.values())))
    from openpyxl import Workbook
    w=Workbook();s=w.active;s.title='Baseline';s.append(list(rows[0]))
    for r in rows:s.append(list(r.values()))
    w.save(HERE/'02_Baseline_Risk_Profiles_25_Agents.xlsx')
    write(HERE/'personas/baseline.json',rows)
    return rows
def run():
    profiles=baseline()
    market=A/'shared/market_snapshot/market.json'
    assert sha(market)==CFG['market_sha256']
    keys=set()
    with (A/'experiments/A_NoMemory/csv/A_group_daily_decisions.csv').open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            assert r['experiment_id']==CFG['experiment_id']
            req=json.loads(r['request'])
            assert json.loads(req['messages'][1]['content'])['人格']==ROSTER[r['agent_id']]['agent_input']
            keys.add((r['agent_id'],r['run_id'],r['decision_date']))
    assert len(keys)==4500
    ready()
    design=[(a,'S'+str(j+1),v,i+1,seed) for a in sorted(ROSTER) for j,v in enumerate(SCENARIOS) for i,seed in enumerate(SEEDS)]
    random.Random(481711).shuffle(design)
    manifest=HERE/'calibration/design.json'
    if manifest.exists():assert read(manifest)==list(map(list,design))
    else:write(manifest,design)
    cfg=dict(experiment_id=EXP,execution_id=EXEC,A=CFG,design_sha256=sha(manifest),precision=0.1,formula='baseline_plus_beta_times_clipped_personal_return_v4',RPI=read(HERE/'analysis_protocol.json'),A_verified_agent_days=len(keys),loss_definition='原始工作簿「資產推估與設定依據」A36',calibration_seeds=SEEDS)
    write(HERE/'01_B_V4_Experiment_Config.json',cfg)
    db=sqlite3.connect(DB,timeout=60)
    db.execute('pragma synchronous=FULL')
    db.execute('create table if not exists risk_calibration_multidimensional(experiment_id text,execution_id text,agent_id text,scenario_id text,repeat_id integer,scenario_return real,seed integer,scores text,prompt_tokens integer,response_tokens integer,elapsed real,raw_path text,primary key(experiment_id,execution_id,agent_id,scenario_id,repeat_id))')
    for aid,s,v,i,seed in design:
        key=(EXP,EXEC,aid,s,i)
        if db.execute('select 1 from risk_calibration_multidimensional where (experiment_id,execution_id,agent_id,scenario_id,repeat_id)=(?,?,?,?,?)',key).fetchone():continue
        path=HERE/'calibration/raw'/aid/(s+'_'+str(i)+'.json')
        pkt=getpacket(path,request(aid,v,seed))
        o=json.loads(pkt['response_raw'])
        assert o['done_reason']=='stop' and o['model']==CFG['model'] and 0<o['prompt_eval_count']<CFG['params']['num_ctx']-CFG['params']['num_predict']
        scores=json.loads(o['message']['content'])
        for d in DIMS:
            val=scores[d]
            assert type(val) in (int,float) and 1<=val<=5 and abs(val*10-round(val*10))<1e-8 and scores[d+'_reason'].strip()
        with db:db.execute('insert into risk_calibration_multidimensional values(?,?,?,?,?,?,?,?,?,?,?,?)',(*key,v,seed,enc(scores),o['prompt_eval_count'],o['eval_count'],pkt['elapsed'],str(path.relative_to(HERE))))
        n=db.execute('select count(*) from risk_calibration_multidimensional').fetchone()[0]
        write(HERE/'checkpoints/calibration.json',dict(completed=n,target=375,utc=stamp()))
        if n==1 or n%10==0:print('CAL',n,'/375',flush=True)
    db.close()
    from coefficients import estimate
    estimate()
if __name__=='__main__':
    with (HERE/'calibration.lock').open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run()

