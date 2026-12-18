from pathlib import Path
from decimal import Decimal as D
import csv, hashlib, json, re, sys, time, urllib.request, uuid

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT.parent.parent
WORK=OUT.parent/'work'
OLD=Path.home()/'Documents/Codex/2026-11-25/files-mentioned-by-the-user-xlsx'
sys.path.insert(0,str(OLD/'market_lab_A_ETF'))
import a_etf_engine as engine
EXP=ROOT.name
PG='research_sim_v2'
ENDPOINT='http://127.0.0.1:11435'
RULES=json.loads((OLD/'outputs/A_MEMORYLESS_ETF/A_RUN_001/config.json').read_text(encoding='utf8'))
CODES=RULES['watchlist']
MODEL=RULES['model']
DIGEST=RULES['digest']
BASE={'commission_rate':'0.001425','min_commission':'1','sell_tax_by_type':RULES['sell_tax_by_type'],
      'sell_tax':'0.003','order_unit':'shares','lot_size':1000,'max_shares_per_order':10000,
      'slippage_bps':'5','money_quantum':'1'}
def enc(o):return json.dumps(o,ensure_ascii=False,default=str,sort_keys=True,separators=(',',':'))
def sha(o):return hashlib.sha256(o).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,o):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        tmp.write_text(json.dumps(o,ensure_ascii=False,default=str,indent=2),encoding='utf8')
        for attempt in range(9):
            try:
                tmp.replace(p)
                return
            except PermissionError:
                if attempt==8:
                    # PostgreSQL owns the checkpoint. A viewer can temporarily lock its display file.
                    if p.parent==ROOT and p.name in ('progress.json','pilot_progress.json','execution_status.json'):
                        print('Deferred status refresh:',p.name,flush=True)
                        return
                    raise
                time.sleep(min(0.05*2**attempt,1))
    finally:
        tmp.unlink(missing_ok=True)
def seal(p,o):
    if p.exists():
        if enc(read(p))!=enc(o):raise ValueError('Frozen source changed: '+str(p))
    else:save(p,o)
def api(path,payload=None):
    req=urllib.request.Request(ENDPOINT+'/api/'+path,data=enc(payload).encode() if payload is not None else None,headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=300) as resp:return resp.read().decode('utf8')
def roster():
    source=OUT/'25位Agent_人物與財務背景及風險特質控制值.json'
    rows=read(source)
    frozen=read(ROOT.parent/'Questionnaire_Validation_V3/09_Final_Passed_Agents.json')
    by={a['agent_id']:a for a in frozen['agents']}
    assert [p['agent_id'] for p in rows]==[f'A{i:02d}' for i in range(1,26)]
    assert len({(p['年齡組代碼'],p['控制碼']) for p in rows})==25
    for p in rows:
        a=by[p['agent_id']]
        bg,risk=p['agent_input']['人物與財務背景'],p['agent_input']['風險特質控制值（1 至 5 分）']
        assert len(bg)==17 and bg['可投資金融資產']>0 and len(risk)==8 and all(1<=x<=5 for x in risk.values())
        assert a['gl_runs']==[int(p['控制碼'][1:])]*3 and len(a['kyc_runs'])==3
        p['initial_cash']=bg['可投資金融資產']
        p['survey_reference']={'version':a['persona_version'],'gl':a['gl_runs'],'kyc':a['kyc_runs'],'tested_text_sha256':a['persona_sha256'],'scope':'問卷凍結全文的實測；本次兩表輸入未獨立重測'}
        p['input_sha256']=sha(enc(p['agent_input']).encode())
    return rows,source
def date_roc(s):
    y,m,d=map(int,re.split(r'\D+',s.strip('日')))
    return f'{y+1911:04}-{m:02}-{d:02}'
def capture(db):
    prior=read(OLD/'outputs/A_MEMORYLESS_ETF/shared/market_snapshot.json')
    days=prior['days']
    assert len(days)==61 and days==sorted(set(days))
    keys=('open_price','high_price','low_price','close_price')
    with db.transaction():
        db.execute('set transaction isolation level repeatable read, read only')
        session=db.execute('select current_database() db, inet_server_port() port, current_user as db_user').fetchone()
        stocks=db.execute('select stock_id,stock_name,industry_id,list_date,market_type from research.stock where stock_id=any(%s) order by 1',(CODES,)).fetchall()
        quotes=db.execute('select stock_id,trade_date,open_price,high_price,low_price,close_price,volume from research.daily_price where stock_id=any(%s) and trade_date between %s and %s order by 2,1',(CODES,days[0],days[-1])).fetchall()
        dist=db.execute('select stock_id,announce_date,ex_date,pay_date,cash_per_unit from research.etf_distribution where stock_id=any(%s) and ex_date between %s and %s order by ex_date,stock_id',(CODES,days[0],days[-1])).fetchall()
    assert session['db']=='alpha' and set(CODES)=={r['stock_id'] for r in stocks}
    assert sorted({str(r['trade_date']) for r in quotes})==days
    adj={day:{} for day in days}; bars={day:{} for day in days}
    for r in quotes:
        day=str(r['trade_date']); c=r['stock_id']; b={k:str(r[k]) for k in keys};b['volume']=r['volume']
        assert engine.valid_bar(b) and all(D(str(prior['bars'][day][c][k]))==D(str(b[k])) for k in (*keys,'volume'))
        adj[day][c]=b
    raw=OLD/'research_outputs/TEJ_ETF_PG_Import/backup/20261203_145635_adj_commit/daily_price_etf_unadjusted.csv'
    hashes={str(raw):sha(raw.read_bytes())}
    for r in csv.DictReader(raw.open(encoding='utf-8-sig')):
        day,c=r['trade_date'],r['stock_id']
        if day not in bars or c not in CODES:continue
        b={k:r[k] for k in keys};b['volume']=int(r['volume'])
        assert b['volume']==adj[day][c]['volume'] and c not in bars[day] and engine.valid_bar(b)
        bars[day][c]=b
    for path in sorted((WORK/'etf_twse').glob('*.json')):
        obj=read(path);c=path.name.split('_')[0]
        assert obj['stat']=='OK' and c in ('1101','1216','2330') and c in obj['title']
        hashes[str(path)]=sha(path.read_bytes())
        for row in obj['data']:
            day=date_roc(row[0])
            if day not in bars:continue
            b=dict(zip(keys,[v.replace(',','') for v in row[3:7]]))
            b['volume']=adj[day][c]['volume']
            assert c not in bars[day] and engine.valid_bar(b)
            bars[day][c]=b
    assert all(set(b)==set(CODES) for b in bars.values())
    # Validate nominal vs adjusted levels at every open/high/low/close, allowing vendor rounding.
    for day in days:
        for c in CODES:
            ratios=[D(adj[day][c][k])/D(bars[day][c][k]) for k in keys]
            assert max(ratios)/min(ratios)<D('1.001'),(day,c,ratios)
    events=[]
    for r in dist:
        ex,pay=str(r['ex_date']),str(r['pay_date'])
        assert r['pay_date'] and pay>=ex and r['cash_per_unit']>0
        events.append(dict(id='CASH-'+r['stock_id']+'-'+ex,symbol=r['stock_id'],kind='cash',ex_date=ex,pay_date=pay,per_share=str(r['cash_per_unit'])))
    stock_events=read(OLD/'outputs/A_MEMORYLESS_Q8/preflight/twse_events.json')['response']['data']
    schedules={'1216':('2026-07-30','2026-09-04','3'),'2330':('2026-09-16','2026-10-08','7.00000137')}
    assert {(r[1],date_roc(r[0]),r[6]) for r in stock_events if r[1] in CODES[:3]}=={(c,s[0],'息') for c,s in schedules.items()}
    for c,(ex,pay,amt) in schedules.items():events.append(dict(id='CASH-'+c+'-'+ex,symbol=c,kind='cash',ex_date=ex,pay_date=pay,per_share=amt))
    assert len({e['id'] for e in events})==len(events)
    return dict(session=session,days=days,ids=CODES,stocks=stocks,bars=bars,adjusted_db_quotes=adj,events=events,etf_distribution_rows=dist,nominal_source_hashes=hashes,instruments={r['stock_id']:engine.instrument_type(r['industry_id']) for r in stocks})
