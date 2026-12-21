"""C2 / D3 V4 (full memory; D3 adds the no-filter group chat) setup; the group is read from configs/group.json. Stage 'env' runs with system python3 (stdlib only); stage 'check' runs inside .venv_d."""
import fcntl,hashlib,json,os,platform,shutil,sqlite3,subprocess,sys,time
from pathlib import Path
from urllib.request import Request,urlopen
H=Path(__file__).resolve().parent
ROOT=Path.home()/'SinoPac_Financial_Research'
C=ROOT/'experiments/C_FinMem_Multidimensional_V4/exec_20261209_8097e63a'
A=ROOT/'A_20261205_v01'
G=json.loads((H/'configs/group.json').read_bytes())  # written by the deploy script: group, chat, memory, num_ctx, experiment_id
EXP=G['experiment_id']
D2B=ROOT/'experiments/D2b_FinMem_Chat_NoFilter_V4/exec_20261214_a2fd7db2'
D2=ROOT/'experiments/D2_FinMem_Chat_V4/exec_20261212_c18ca7e3'
D1=ROOT/'experiments/D_FinMem_Social_V4/exec_20261211_f9b5d3bc'
NUM_CTX=int(G['num_ctx'])
NUM_PREDICT=768
CEXP='ETFMEM_V4_C_FINMEM_MULTIDIM_RPI_QWEN38_Q8'
B=ROOT/'experiments/B_PartialMemory_Multidimensional_V4'/json.loads((C/'01_C_V4_Experiment_Config.json').read_bytes())['B_execution_id']
def read(p):return json.loads(p.read_bytes())
def write(p,o):
    p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(o,ensure_ascii=False,indent=2),'utf8');tmp.replace(p)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def api(url,path,body=None,timeout=15):
    req=Request(url+'/api/'+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
    with urlopen(req,timeout=timeout) as res:return json.load(res)
# Files copied byte-identical from the C execution (C froze them or they are C analysis helpers).
IDENTICAL=['finmem.py','frozen_engine.py','gpu_probe.py','pinned_service.py','analyze_rpi.py','analyze_behavior_change.py','analyze_risk_exposure.py',
           'account_metrics.py','paired_c.py','adjusted_prices.csv','price_provenance.json','trading_input_from_workbook.json','05_Baseline_Risk_Profiles.xlsx',
           '06_Frozen_Risk_Coefficients.json','finmem_config.json','configs/embedding.json','configs/embed_service.json',
           'source_code/A_frozen/a_etf_engine.py','source_code/A_frozen/daily_v2.py','source_code/A_frozen/engine_base.py','requirements_c_v4.txt']
# Files copied from C with recorded literal substitutions only (names of the D config/database/setup module).
PATCHED={'preflight.py':[(CEXP,EXP),('C_V4.sqlite3','D2_V4.sqlite3')],
         'memory_io.py':[('01_C_V4_Experiment_Config.json','01_D2_V4_Experiment_Config.json'),('from setup_c import api','from setup_d2 import api')],
         'common.py':[('01_C_V4_Experiment_Config.json','01_D2_V4_Experiment_Config.json')],
         'test_finmem.py':[('from decision_c import *','from decision_d2 import *'),('from setup_c import B,api','from setup_d2 import B,api'),('environment_c_v4.json','environment_d2.json'),('01_C_V4_Experiment_Config.json','01_D2_V4_Experiment_Config.json')]}
def env_stage():
    v=H/'.venv_d2';log=[]
    if not v.exists():subprocess.run(['/usr/bin/python3','-m','venv','--without-pip',str(v)],check=True)
    py=v/'bin/python'
    assert subprocess.check_output([py,'-c','import platform;print(platform.python_version())'],text=True).strip()==subprocess.check_output([C/'.venv_c_v4/bin/python','-c','import platform;print(platform.python_version())'],text=True).strip()
    site=Path(subprocess.check_output([py,'-c',"import sysconfig;print(sysconfig.get_paths()['purelib'])"],text=True).strip())
    src=C/'.venv_c_v4'/site.relative_to(v)
    if not (site/'pandas').exists():
        shutil.copytree(src,site,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'));log.append('copied C site-packages')
    shutil.copyfile(C/'requirements_c_v4.lock.txt',H/'requirements_c_v4.lock.txt')
    r=subprocess.run([py,'-m','pip','install','--no-input','--disable-pip-version-check','-r',str(H/'requirements_c_v4.lock.txt')],capture_output=True,text=True)
    log.append(r.stdout[-3000:]+r.stderr[-2000:]);assert r.returncode==0,r.stderr
    installed=[x for x in r.stdout.splitlines() if x.startswith('Successfully installed')]
    chk=subprocess.run([py,'-m','pip','check'],capture_output=True,text=True);assert chk.returncode==0,chk.stdout
    (H/'requirements_d2.lock.txt').write_bytes(subprocess.check_output([py,'-m','pip','freeze','--disable-pip-version-check']))
    write(H/'logs/env_stage.json',dict(python=str(py),pip_install_tail=log,installed=installed,pip_check=chk.stdout.strip(),lock_equal_C=(H/'requirements_d2.lock.txt').read_bytes()==(C/'requirements_c_v4.lock.txt').read_bytes()))
    print('ENV OK installed',installed or 'none (all satisfied from C lock)','pip check:',chk.stdout.strip(),flush=True)
def copy_inputs():
    frozen=read(C/'configs/formal_freeze.json')
    bad=[f for f,h in frozen['files'].items() if sha(C/f)!=h]
    assert not bad,('C frozen files changed',bad)
    for f in IDENTICAL:
        d=H/f;d.parent.mkdir(parents=True,exist_ok=True)
        if not d.exists():shutil.copyfile(C/f,d)
        assert sha(d)==sha(C/f),f
    for f,subs in PATCHED.items():
        text=(C/f).read_text('utf8')
        for a,b in subs:
            assert a in text,(f,a);text=text.replace(a,b)
        if not (H/f).exists():(H/f).write_text(text,'utf8')
        assert (H/f).read_text('utf8')==text,f
    proto=read(C/'analysis_protocol.json');proto['target_experiment']=EXP;write(H/'analysis_protocol.json',proto)
    return frozen
def check_stage():
    sys.path.insert(0,str(H))
    cfg=read(C/'01_C_V4_Experiment_Config.json');frozen=copy_inputs()
    with sqlite3.connect((C/'database/C_V4.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
        cc=db.execute('select count(*) from checkpoints').fetchone()[0];cr=db.execute('select count(*) from memory_reflections').fetchone()[0]
        toks=[json.loads(r)['prompt_tokens'] for r, in db.execute('select record from query_embeddings where experiment_id=?',(CEXP,))]
    assert cc==4500 and cr==450,(cc,cr)
    with sqlite3.connect((C/'database/C_V4.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
        keys=('decision_date','fill_date','action','symbol','quantity','reason','status','execution_price','filled_shares','commission','tax','realized_pnl','unrealized_pnl','daily_return_pct','equity_change')
        hist={}
        for a,r,e in db.execute('select agent_id,run_id,event from memory_events where experiment_id=? and day_index<59',(CEXP,)):
            e=json.loads(e);hist.setdefault((a,r),[]).append({**{k:e[k] for k in keys},'拒單原因':e['rejection'],'帳戶收盤價值':e['equity_after']})
        refl={}
        for a,r,x in db.execute('select agent_id,run_id,record from memory_reflections where experiment_id=?',(CEXP,)):refl.setdefault((a,r),[]).append(json.loads(x)['reflection'])
    chars={k:len(json.dumps(v,ensure_ascii=False,separators=(',',':')))+len(json.dumps(refl.get(k,[]),ensure_ascii=False,separators=(',',':'))) for k,v in hist.items()}
    worst=max(chars,key=chars.get)
    # observed 1.83-1.84 chars per token on D2 prompts; 1.5 is used to stay on the safe side. Rest of prompt: D2 largest prompt 4,778 tokens incl. 5-day memory + chat.
    import history  # D3H: the day-60 prompt also carries the 60-day OHLCV block; digits are counted one token per character
    hist_block=history.block(json.loads((A/'shared/market_snapshot/market.json').read_bytes())['days'][59])
    est=int(chars[worst]/1.5)+(4800 if G['chat'] else 3000)+(59*120 if G['chat'] else 0)+len(json.dumps(hist_block,ensure_ascii=False,separators=(',',':')))
    write(H/'reports/full_memory_length_estimate.json',dict(worst_agent_run=list(worst),history_and_reflection_chars=chars[worst],estimated_day60_prompt_tokens=est,limit=NUM_CTX-NUM_PREDICT,
          rule='C formal records of days 1-59 and all 6 reflections of the longest agent-run, chars/1.5 + rest of prompt (+59x120 tokens of cited chat for D3)'))
    # Real-tokenizer probe (run by the workflow on the pinned model before the pilot): the worst agent-run's 59 C records + 6 C reflections
    # (+ for D3 the 24 longest D2 messages as a chat block and 2 of them cited on each of the 59 days); persona, market, system text and schema add <= 2,000 tokens.
    probe={'過去所有交易日的個人經驗':hist[worst],'全部階段反思（長期記憶）':refl.get(worst,[])}
    if G['chat']:
        with sqlite3.connect((D2/'database/D2_V4.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
            msgs=sorted((json.loads(r)['message'] or '' for r, in db.execute('select record from chat_posts')),key=len,reverse=True)[:24]
        for j,h in enumerate(probe['過去所有交易日的個人經驗']):h['當日引用的群組訊息']=[['成員%02d'%(j%25+1),msgs[j%24]],['成員%02d'%((j+7)%25+1),msgs[(j+7)%24]]]
        probe['投資人交流群組']=[['M%010d'%k,'成員%02d'%(k+1),x] for k,x in enumerate(msgs)]
    probe.update(hist_block)  # D3H
    probe['目前情緒狀態']={'說明':'依你的帳戶損益與市場近期變化整理出的你目前的感受。','愉快程度':'-3（相當不愉快；範圍 -3 至 +3）','緊張程度':'6（非常緊張；範圍 0 至 6）'}  # E (longest wording)
    write(H/'reports/full_memory_probe.json',dict(source=f'C formal {worst[0]} {worst[1]} days 1-59',overhead_tokens=2000,
          messages=[dict(role='user',content=json.dumps(probe,ensure_ascii=False,separators=(',',':')))]))
    assert sha(A/'shared/market_snapshot/market.json')==cfg['A']['market_sha256']
    roster=read(A/'shared/personas/agents.json');assert sorted(p['agent_id'] for p in roster)==[f'A{i:02d}' for i in range(1,26)]
    assert read(H/'trading_input_from_workbook.json')=={r['agent_id']:r['agent_input'] for r in roster}
    addendum=(C/'c_reflection_resume_v1.py').read_text('utf8');ns={}
    exec(addendum[addendum.index('GUIDANCE ='):addendum.index('def invalid_reason')],ns)
    write(H/'configs/reflection_addendum.json',dict(source=str(C/'c_reflection_resume_v1.py'),source_sha256=sha(C/'c_reflection_resume_v1.py'),guidance=list(ns['GUIDANCE']),
          rule='after the three standard reflection attempts fail validation, up to three additional short-answer attempts with these instructions; first valid accepted; all originals retained; never hand-filled, skipped or extended'))
    import chat
    spec=dict(chat.TEMPLATE)
    write(H/'configs/chat_spec.json',spec)
    members=chat.roster([p['agent_id'] for p in roster])
    write(H/'configs/chat_roster.json',members)
    import pandas as pd
    pd.DataFrame(members).to_csv(H/'chat_roster.csv',index=False,encoding='utf-8-sig')
    files=['chat_roster.csv','configs/chat_spec.json','configs/chat_roster.json']
    hashes={f:sha(H/f) for f in files}
    (H/'chat_SHA256SUMS.txt').write_text(''.join(f'{v}  {k}\n' for k,v in hashes.items()),'utf8')
    pin=read(H/'configs/pinned_endpoint.json');emb=read(H/'configs/embedding.json')
    tags=api(pin['endpoint'],'tags')['models'];assert any(m['name']==cfg['A']['model'] and m['digest']==cfg['A']['digest'] for m in tags)
    etags=api(emb['endpoint'],'tags')['models'];assert any(m['name']==emb['model'] and m['digest']==emb['digest'] for m in etags)
    envp=(Path('/proc')/str(pin['pid'])/'environ').read_bytes().split(b'\0');assert ('CUDA_VISIBLE_DEVICES='+pin['gpu_uuid']).encode() in envp
    show=api(pin['endpoint'],'show',dict(model=cfg['A']['model']))
    from gpu_d import measure
    gpu=measure()
    write(H/'01_D2_V4_Experiment_Config.json',dict(experiment_id=EXP,execution_id=H.name,C_execution_id=C.name,B_execution_id=cfg['B_execution_id'],
          D1_execution_id=D1.name,C_freeze=frozen['files'],B_freeze=cfg['B_freeze'],A=cfg['A'],inference_params={**cfg['A']['params'],'num_ctx':NUM_CTX,'num_predict':NUM_PREDICT},endpoint=pin['endpoint'],C_endpoint=cfg['endpoint'],hardware=dict(C='NVIDIA RTX A6000 (GPU 1, '+cfg['endpoint']+')',D2=pin['gpu_name']+' (GPU '+str(pin['gpu_index'])+', '+pin['endpoint']+')',note=pin.get('authorization','')),working_days=cfg['working_days'],reflection_days=cfg['reflection_days'],
          coef_sha256=cfg['coef_sha256'],group=G,memory='full: every earlier trading day of the run + every available reflection, never dropped',chat=spec if G['chat'] else None,chat_sha256=hashes,reflection_addendum=read(H/'configs/reflection_addendum.json')))
    tests=env_tests()
    session=os.getenv('SSH_CONNECTION','').split()
    e=dict(host=platform.node(),account=subprocess.check_output(['id','-un'],text=True).strip(),home=str(Path.home()),python=platform.python_version(),
           python_executable=sys.executable,venv=str(H/'.venv_d2'),server=session[-2:] if session else [],tmux=shutil.which('tmux'),
           requirements_lock_sha256=sha(H/'requirements_d2.lock.txt'),lock_identical_to_C=(H/'requirements_d2.lock.txt').read_bytes()==(C/'requirements_c_v4.lock.txt').read_bytes(),
           env_stage=read(H/'logs/env_stage.json'),tests=tests,chat=dict(endpoint=pin['endpoint'],model=cfg['A']['model'],digest=cfg['A']['digest'],params={**cfg['A']['params'],'num_ctx':NUM_CTX,'num_predict':NUM_PREDICT},
           think=cfg['A']['think'],pid=pin['pid'],gpu_uuid=pin['gpu_uuid'],details=show.get('details'),ollama=api(pin['endpoint'],'version')),
           embedding=emb,embedding_version=api(emb['endpoint'],'version'),gpu=gpu,disk_free_GiB=shutil.disk_usage(H).free//2**30,
           C_formal_prompt_tokens=dict(n=len(toks),max=max(toks),p99=sorted(toks)[int(.99*len(toks))],over_3500=sum(t>3500 for t in toks)))
    write(H/'environment_d2.json',e)
    lines=[f'# {G["group"]} V4（完全記憶{"＋群組聊天、訊息不過濾" if G["chat"] else ""}）環境報告','',f'- 主機 {e["host"]}，帳號 {e["account"]}，Python {e["python"]}（與 C 組 .venv_c_v4 相同主次版本）',
           f'- 虛擬環境 {e["venv"]}；套件由 C 組 .venv_c_v4 複製後以 python -m pip install -r requirements_c_v4.lock.txt 核對補裝；pip check：{e["env_stage"]["pip_check"]}',
           f'- requirements_d2.lock.txt 與 C 組鎖定檔完全相同：{e["lock_identical_to_C"]}',
           f'- 測試：{json.dumps(tests,ensure_ascii=False)}',
           f'- 交易模型 {cfg["A"]["model"]} digest {cfg["A"]["digest"]}，參數 {json.dumps({**cfg["A"]["params"],"num_ctx":NUM_CTX,"num_predict":NUM_PREDICT})}（C 組 num_ctx 4096、num_predict 384），think={cfg["A"]["think"]}，端點 {pin["endpoint"]}（pid {pin["pid"]}，{pin.get("gpu_name","")} {pin["gpu_uuid"]}；C 組為 RTX A6000）',
           f'- 嵌入模型 {emb["model"]} digest {emb["digest"]}，CPU 端點 {emb["endpoint"]}',
           f'- C 組正式交易 prompt tokens：最大 {e["C_formal_prompt_tokens"]["max"]}，P99 {e["C_formal_prompt_tokens"]["p99"]}，C 上限 3712；{G["group"]} 上限 {NUM_CTX-NUM_PREDICT}；第 60 日完全記憶估計 {read(H/"reports/full_memory_length_estimate.json")["estimated_day60_prompt_tokens"]} tokens',
           f'- GPU：{json.dumps(gpu)}','','```json',json.dumps(e,ensure_ascii=False,indent=2),'```']
    (H/'04_D2_Environment_Report.md').write_text('\n'.join(lines)+'\n','utf8')
    compat(cfg,frozen,spec)
    print('CHECK OK',H.name,'C max prompt tokens',e['C_formal_prompt_tokens'],flush=True)
def env_tests():
    import importlib,tempfile
    mods=['ollama','requests','httpx','pydantic','tenacity','numpy','pandas','scipy','statsmodels','sklearn','pyarrow','openpyxl','matplotlib','seaborn','tqdm','pytest']
    imp={m:getattr(importlib.import_module(m),'__version__','ok') for m in mods}
    import pandas as pd
    with tempfile.TemporaryDirectory(dir=H) as t:
        t=Path(t);db=sqlite3.connect(t/'x.sqlite3');db.execute('create table x(a text,b real)');db.execute('insert into x values(?,?)',('測試',1.5));db.commit();db.close()
        back=sqlite3.connect(t/'x.sqlite3').execute('select * from x').fetchall();assert back==[('測試',1.5)]
        f=pd.DataFrame({'agent':['A01','A02'],'v':[1.25,2.5]});f.to_excel(t/'x.xlsx',index=False);f.to_parquet(t/'x.parquet',index=False)
        assert pd.read_excel(t/'x.xlsx').equals(f) and pd.read_parquet(t/'x.parquet').equals(f)
    return dict(imports=imp,sqlite_roundtrip=True,excel_roundtrip=True,parquet_roundtrip=True)
FULL_NOTE_TEXT='「過去所有交易日的個人經驗」依日期列出本次模擬開始以來你每一個交易日的決策與結果，未刪減；「全部階段反思（長期記憶）」列出已完成的所有階段反思。'
def compat(cfg,frozen,spec):
    import pandas as pd
    import chat
    D=H;rows=[]
    def add(item,c,d,note=''):rows.append(dict(item=item,C=str(c),D=str(d),same=str(c)==str(d),note=note))
    add('Persona 檔 agents.json SHA256',sha(A/'shared/personas/agents.json'),sha(A/'shared/personas/agents.json'),'同一份 A01–A25 人物與財務背景及風險特質控制值')
    add('trading_input_from_workbook.json',sha(C/'trading_input_from_workbook.json'),sha(D/'trading_input_from_workbook.json'))
    add('市場快照 market.json',cfg['A']['market_sha256'],sha(A/'shared/market_snapshot/market.json'))
    add('標的池',cfg['A']['symbols'],cfg['A']['symbols'])
    add('交易日數 / 首末日',(len(cfg['A']['decision_dates']),cfg['A']['decision_dates'][0],cfg['A']['decision_dates'][-1]),(len(cfg['A']['decision_dates']),cfg['A']['decision_dates'][0],cfg['A']['decision_dates'][-1]))
    add('初始現金（25 人）',[p['initial_cash'] for p in read(A/'shared/personas/agents.json')],[p['initial_cash'] for p in read(A/'shared/personas/agents.json')])
    add('費稅、零股、成交價',cfg['A']['fees'],cfg['A']['fees'],'同一 A 組凍結引擎 settle：次日開盤價、5 bps 滑價、零股以股為單位')
    pin=read(D/'configs/pinned_endpoint.json')
    add('推論硬體 / 端點','NVIDIA RTX A6000（GPU 1，'+cfg['endpoint']+'）',pin['gpu_name']+'（GPU '+str(pin['gpu_index'])+'，'+pin['endpoint']+'）','與 C 組同一張卡與同一端點' if pin['endpoint']==cfg['endpoint'] else '使用者授權 GPU 1 與 GPU 0 何者先空出就使用；不同 GPU 的浮點運算結果可能不同，C/D2 差異需納入此因素')
    add('交易模型 / digest',(cfg['A']['model'],cfg['A']['digest']),(cfg['A']['model'],cfg['A']['digest']))
    grp=G['group'];chat_on=G['chat']
    add('推論參數',cfg['A']['params'],{**cfg['A']['params'],'num_ctx':NUM_CTX,'num_predict':NUM_PREDICT},f'num_ctx 4096 → {NUM_CTX}：完全記憶第 60 日要列出 59 天紀錄與 5 則反思（每天約 400 字），C 的 4096 放不下；num_predict 384 → 768 與 D2/D2b 相同。C2 與 D3 用同一組參數。溫度、seed 不變；交易、發言與反思請求一律適用')
    add('記憶方式','FinMem：近 5 日經驗＋依新近、相關、重要性檢索最多 6 則長期記憶，會淡忘','完全記憶：本 Run 過去所有交易日的紀錄（與 C 近 5 日經驗同格式、同欄位，含拒單原因、帳戶收盤價值）全部列出，不檢索、不淡忘；每 10 日反思照做，已完成的全部列出','使用者 2026-12-14 決定「C 組想做完全記憶，每次實驗都記所有天數」')
    add('Prompt 長度上限',4096-384,NUM_CTX-NUM_PREDICT,'num_ctx − num_predict；第 60 日長度先以模型實測（reports/full_memory_probe_result.json）')
    add('Prompt 超長處理','依序移除分數最低的已選記憶後重試','不刪減任何記憶；放不下即停止並寫 reports/context_incompatible.json','完全記憶不得被截斷')
    add('回應總長檢查（prompt＋輸出）','≥ 4096 判無效（A 凍結解析器）',f'≥ {NUM_CTX} 判無效（以 num_ctx 套用同一規則，其餘凍結檢查不變）','沿用 D2 修正：凍結程式寫死 4096，不修改凍結程式')
    add('think / stream',(cfg['A']['think'],cfg['A']['stream']),(cfg['A']['think'],cfg['A']['stream']))
    add('Run seeds',cfg['A']['seeds'],cfg['A']['seeds'])
    add('FinMem 設定 finmem_config.json',sha(C/'finmem_config.json'),sha(D/'finmem_config.json'),'檔案相同；完全記憶下不再用於檢索、淡忘或升層，只沿用記憶與反思的資料表')
    add('反思週期',cfg['reflection_days'],cfg['reflection_days'])
    add('反思補答規則','c_reflection_resume_v1（C 正式執行中途核准後續跑套用）','同一 GUIDANCE，自開跑即內建於 decision_d2.py','規則內容相同；套用時點不同')
    add('動態風險係數',sha(C/'06_Frozen_Risk_Coefficients.json'),sha(D/'06_Frozen_Risk_Coefficients.json'))
    add('RPI 公式','mean(clip(baseline+beta*clip(5日報酬pp,-5,5),1,5))','相同（common.profile 相同，仍只用最近 5 日報酬）')
    add('A 組凍結引擎原始碼',[sha(C/'source_code/A_frozen'/f) for f in ('a_etf_engine.py','daily_v2.py','engine_base.py')],[sha(D/'source_code/A_frozen'/f) for f in ('a_etf_engine.py','daily_v2.py','engine_base.py')])
    add('嵌入模型',read(C/'configs/embedding.json')['digest'],read(D/'configs/embedding.json')['digest'],'仍計算並記錄，但完全記憶不用它排序')
    add('帳戶與記憶初始化','每 Run 獨立初始化','每 Run 獨立初始化，未載入 A/B/C/D1/D2/D2b 交易、反思或聊天')
    if chat_on:
        add('社交資訊','無','25 人群組聊天：每個交易日收盤後、決策前，每人先發一則 ≤60 字訊息（看不到他人發言），說明下一交易日打算怎麼操作與原因；25 則都完成後建立不可變快照，再各自看其他 24 則後決策','與 D2b 相同的聊天規則（不過濾）；差別只在記憶方式')
        add('發言請求','（無）','獨立 system prompt（chat.POST_SYSTEM）＋與決策相同的人格、帳戶、市場、完全記憶與全部反思；輸出 {message}','每 Agent-Day 多一次模型呼叫')
        add('訊息檢查','（無）','不過濾任何內容；只有空白或無法解析 → 無有效發言。發言提示只要求不透露風險特質分數或帳戶金額，事後稽核、不攔截','D2（V1）曾過濾數字＋單位，使用者 2026-12-14 決定改為不擋')
        add('成員代號','（無）','成員01–成員25，依 SHA256("D2_CHAT_V1|"+agent_id) 排序；與 D2、D2b 相同')
        add('System prompt 追加句','長期記憶僅供參考…used_memory_ids…',chat.SYSTEM_NOTE)
        add('User JSON 區塊','（無）',f'「{spec["block"]}」：[中性提示句, 欄位表頭, 其他 24 位成員各一列 [訊息ID, 成員, 訊息]]；自己的發言不列出','每日都有（含第 1 日）')
        add('決策 JSON 引用欄位','used_memory_ids','used_memory_ids（反思 ID）+ used_chat_message_ids（聊天引用最多 5 則）','分開驗證、分開統計')
        add('聊天寫入記憶','（無）','當日有效引用的訊息列在該日紀錄的「當日引用的群組訊息」，之後每天都看得到（不淡忘）；同時存為 chat 記憶 C{日}')
        add('正式執行順序','每日 A01→A25','每日先 A01→A25 全部發言，再 A01→A25 決策（前測交替正序、反序、固定種子隨機序）')
    else:
        add('社交資訊','無','無（與 C 相同）','C2 只改記憶方式；與 D3 程式相同、關閉聊天')
        add('決策 JSON 引用欄位','used_memory_ids','used_memory_ids（反思 ID）')
        add('正式執行順序','每日 A01→A25','每日 A01→A25（前測交替正序、反序、固定種子隨機序）')
    add('System prompt 完全記憶說明','（無）',FULL_NOTE_TEXT)
    add('資料庫','database/C_V4.sqlite3','database/D2_V4.sqlite3（本組獨立資料夾；C、D1、D2、D2b 結果保留於 '+', '.join((C.name,D1.name,D2.name,D2B.name))+'）')
    for f,subs in PATCHED.items():add('程式 '+f,sha(C/f),sha(D/f),'僅字面替換：'+'; '.join(f'{a}→{b}' for a,b in subs))
    add('決策主程式','decision_c.py '+sha(C/'decision_c.py'),'decision_d2.py '+sha(D/'decision_d2.py'),'D2b 程式改為完全記憶；C2 與 D3 為同一份程式，以 configs/group.json 的 chat 開關區分')
    f=pd.DataFrame(rows)
    with pd.ExcelWriter(H/f'03_C{G["group"]}_Compatibility_Report.xlsx') as w:
        f.to_excel(w,sheet_name='compatibility',index=False);s=w.sheets['compatibility'];s.freeze_panes='B2';s.auto_filter.ref=s.dimensions
        for col,width in zip('ABCDE',(28,60,60,8,50)):s.column_dimensions[col].width=width
if __name__=='__main__':
    with (H/'setup.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        {'env':env_stage,'check':check_stage}[sys.argv[1]]()
