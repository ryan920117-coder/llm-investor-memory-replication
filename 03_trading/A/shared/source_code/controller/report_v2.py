import csv, statistics, subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from market_v2 import *

def csvfile(name,headers,rows):
    path=ROOT/name
    temp=path.with_suffix('.tmp')
    with temp.open('w',encoding='utf-8-sig',newline='') as f:
        out=csv.writer(f);out.writerow(headers);out.writerows(rows)
    temp.replace(path)

def publish(db,c,m,people):
    prefix=PG+'.'
    rows=db.execute(f"""select d.run_id,d.agent_id,d.day_index,d.decision_date,d.fill_date,
    d.decision,t.execution,p.state,p.valuation from {prefix}daily_decisions d
    join {prefix}transactions t using(experiment_id,run_id,agent_id,day_index)
    join {prefix}portfolio_daily p using(experiment_id,run_id,agent_id,day_index)
    where experiment_id=%s and d.run_id in ('R1','R2','R3') order by 1,2,3""",(EXP,)).fetchall()
    people_by_id={p['agent_id']:p for p in people}
    assert len(rows)==4500 and set(Counter((r['run_id'],r['agent_id']) for r in rows).values())=={60}
    decisions=[];tx=[]; portfolios=[];grouped=defaultdict(list)
    counts=Counter();statuses=Counter();odd=0
    for row in rows:
        run,aid,i=row['run_id'],row['agent_id'],row['day_index']
        p=people_by_id[aid];o,x,s,v=row['decision'],row['execution'],row['state'],row['valuation']
        obs,fill=map(str,(row['decision_date'],row['fill_date']))
        assert (obs,fill)==tuple(m['days'][i:i+2])
        raw=ROOT/'raw'/run/aid/f'{i:02d}.json'
        pkt=read(raw);wire=json.loads(pkt['response_raw'])
        assert pkt['model_digest']==DIGEST and pkt['request']['options']['seed']==36+int(run[1])
        assert len(pkt['request']['messages'])==2 and json.loads(pkt['request']['messages'][1]['content'])['人格']==p['agent_input']
        assert abs(D(v['equity'])-p['initial_cash']-D(v['realized'])-D(v['unrealized'])-D(v['dividends_earned']))<D('0.000001')
        counts[o['action'] or 'INVALID']+=1;statuses[x['status']]+=1;odd+=x['odd_shares']>0
        ids=[run,aid,i+1,obs,fill]
        decisions.append(ids+[o['action'],o['symbol'],o['quantity'],o['reason'],o['confidence'],x['status'],str(raw.relative_to(ROOT)),pkt['started'],pkt['ended'],wire.get('prompt_eval_count'),wire.get('eval_count')])
        tx.append(ids+[o['action'],o['symbol'],o['quantity'],x['status'],x['filled_shares'],x['odd_shares'],x.get('price'),x['gross'],x['commission'],x['tax'],x['error']])
        portfolios.append(ids+[s['cash'],enc(s['positions']),enc(s['cost']),v['holdings_value'],v['receivables_value'],v['dividends_earned'],v['realized'],v['unrealized'],v['equity']])
        grouped[run,aid].append(row)
    headers=['Run','Agent ID','決策序號','決策日','成交及評價日']
    csvfile('05_A_Daily_Decisions.csv',headers+['行動','代號','委託股數','理由','信心','執行狀態','原始要求與回覆','起始 UTC','結束 UTC','輸入 token','輸出 token'],decisions)
    csvfile('06_A_Transactions.csv',headers+['行動','代號','委託股數','狀態','成交股數','其中零股','模擬成交單價','成交金額','手續費','證交稅','拒單原因'],tx)
    csvfile('07_A_Daily_Portfolio.csv',headers+['可用現金','持股明細','持股總成本','持股市值','應收股息','累計應得股息','已實現損益','未實現損益','總資產'],portfolios)
    performance=[['Run','Agent ID','年齡組','風險組','初始現金','期末淨值','報酬率（%）','最大回撤（%）','實際成交筆數','持有現金比例（%）']]
    for (run,aid),rs in grouped.items():
        p=people_by_id[aid];initial=D(p['initial_cash']);peak=initial;dd=D(0)
        for row in rs:
            eq=D(row['valuation']['equity']);peak=max(peak,eq);dd=max(dd,1-eq/peak)
        performance.append([run,aid,p['年齡組代碼'],p['控制碼'],int(initial),float(eq),float((eq/initial-1)*100),float(dd*100),sum(r['execution']['status']=='FILLED' for r in rs),float(D(rs[-1]['state']['cash'])/eq*100)])
    risk=[['風險組','Agent 數','Agent × Run 數','平均報酬率（%）','報酬率中位數（%）','平均最大回撤（%）','平均成交筆數']]
    for g in sorted({p['控制碼'] for p in people}):
        sub=[r for r in performance[1:] if r[3]==g]
        risk.append([g,len({r[1] for r in sub}),len(sub),statistics.mean(r[6] for r in sub),statistics.median(r[6] for r in sub),statistics.mean(r[7] for r in sub),statistics.mean(r[8] for r in sub)])
    stab=[['Agent ID','種子37報酬率（%）','種子38報酬率（%）','種子39報酬率（%）','跨種子報酬標準差（百分點）','三次有效決策日','三次行動一致日','三次指令完全一致日']]
    for p in people:
        aid=p['agent_id'];returns=[r[6] for r in performance[1:] if r[1]==aid]
        triples=zip(*(grouped[run,aid] for run in ('R1','R2','R3')))
        valid=actionmatch=fullmatch=0
        for triple in triples:
            os=[r['decision'] for r in triple]
            if any(o['action'] is None for o in os):continue
            valid+=1;actionmatch+=len({o['action'] for o in os})==1
            fullmatch+=len({(o['action'],o['symbol'],o['quantity']) for o in os})==1
        stab.append([aid,*returns,statistics.stdev(returns),valid,actionmatch,fullmatch])
    tables={'08_A_Performance':{'逐人績效':performance},'09_A_Risk_Group_Analysis':{'風險組別':risk},'10_A_Retest_Stability':{'跨種子穩定性':stab}}
    save(ROOT/'frozen/report_tables.json',tables)
    node=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
    subprocess.run([str(node),str(ROOT/'controller/sheets.mjs'),'results'],check=True)
    errors=db.execute(f'select run_id,agent_id,day_index,error_type,attempt,detail from {prefix}error_logs where experiment_id=%s order by 1,2,3,4',(EXP,)).fetchall()
    csvfile('11_A_Error_Audit.csv',['Run','Agent','決策序號','錯誤類型','嘗試','細節'],([r['run_id'],r['agent_id'],r['day_index']+1,r['error_type'],r['attempt'],r['detail']] for r in errors))
    save(ROOT/'final_counts.json',dict(formal=4500,pilot=3,actions=counts,statuses=statuses,odd_lot_fills=odd,error_rows=len(errors)))
    (ROOT/'13_A_Execution_Report.md').write_text(
        f"# 新版 A 組執行結果\n\n正式完成 4,500 個 Agent-Day。另有 3 份 A01 先導測試，統計分開。\n\n"
        f"決策 BUY {counts['BUY']}、SELL {counts['SELL']}、HOLD {counts['HOLD']}、無效 {counts['INVALID']}。"
        f"成交 {statuses['FILLED']} 筆，其中 {odd} 筆含零股，拒單 {statuses['REJECTED']} 筆。\n\n"
        f"期間 {m['days'][0]} 至 {m['days'][-2]} 決策，最後成交與評價日 {m['days'][-1]}。資料庫 alpha，結果 schema {PG}。"
        f"模型 {MODEL}，digest {DIGEST}，端點 {ENDPOINT}。\n\n"
        "使用 25 筆原始雙表輸入。逐日指令、實際成交、持股與費稅可用 Run、Agent ID 和決策序號對應。"
        "相同價格路徑和同一人格的三次結果來自三個種子，分組彙總屬描述統計。\n",encoding='utf8')
    import openpyxl
    for filename,sheets in tables.items():
        book=openpyxl.load_workbook(ROOT/(filename+'.xlsx'),read_only=True)
        for title,values in sheets.items():assert len(list(book[title].values))==len(values)
    for n in range(1,14):assert len(list(ROOT.glob(f'{n:02}_*')))==1, n
    print('COMPLETE',dict(counts),dict(statuses),'odd lot fills',odd,flush=True)
