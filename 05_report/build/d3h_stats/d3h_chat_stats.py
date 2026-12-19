# usage (from the repo root, after unzipping 03_trading/D3/15_Daily_Decisions.csv.zip and 03_trading/D3H/database/D2_V4.sqlite3.zip):
#   python 05_report/build/d3h_stats/d3h_chat_stats.py 03_trading/D3 03_trading/D3H/database/D2_V4.sqlite3 flagged_posts.csv
"""Read-only: section 3.2 stats for D3H with the D3 definitions (reports_d3.compliance core rules, chat_analysis.herding)."""
import sys, json, re, sqlite3, itertools, types
import numpy as np, pandas as pd
D3, DB, OUT = sys.argv[1:4]
src = open(f'{D3}/reports_d3.py', encoding='utf8').read()
blk = src[src.index('RISK_TERMS='):src.index('def chat_overall')]
ns = {'re': re, 'pd': pd}; exec(blk, ns); compliance = ns['compliance']
sys.path.insert(0, D3); from chat_analysis import herding
# validation on D3 posts
p3 = pd.read_csv(f'{D3}/40_Chat_Posts.csv', dtype=str); p3['Day'] = p3.Day.astype(int)
ov, summ, det, core, _ = compliance(p3, {})
print('D3 core flagged posts', int(ov.posts_flagged_risk_or_amount.iloc[0]), '(report: 44)')
db = sqlite3.connect('file:' + DB + '?mode=ro', uri=True)
rows = []
for aid, run, day, rec in db.execute('select agent_id,run_id,id,record from chat_posts'):
    r = json.loads(rec); rows.append(dict(author_id=aid, run_id=run, trade_date=day, Day=r['day'] + 1, status=r['status'], message=r.get('message')))
ph = pd.DataFrame(rows); print('D3H posts', len(ph), ph.status.value_counts().to_dict())
ov, summ, det, core, by = compliance(ph, {})
print('D3H core flagged posts', int(ov.posts_flagged_risk_or_amount.iloc[0]))
core.drop_duplicates(['author_id', 'run_id', 'trade_date'])[['author_id', 'trade_date', 'rule', 'matched', 'message']].sort_values(['author_id', 'trade_date']).to_csv(OUT, index=False, encoding='utf-8-sig')
# decisions
def acts(dec):
    d = dec.copy(); j = d.decision.map(json.loads); d['action'] = j.map(lambda x: x.get('action')); d['symbol'] = j.map(lambda x: x.get('symbol')); return d
h = acts(pd.read_sql_query('select agent_id,run_id,trade_date,day_index,decision from daily_decisions', db)); h['day_index'] = h.day_index.astype(int)
d3 = acts(pd.read_csv(f'{D3}/15_Daily_Decisions.csv', usecols=['agent_id', 'run_id', 'trade_date', 'day_index', 'decision']))
r1 = d3[d3.run_id == 'R1']
m = h.merge(r1, on=['agent_id', 'day_index'], suffixes=('_h', '_d'))
print('same action D3H vs D3 R1', round(100 * (m.action_h == m.action_d).mean(), 1), 'n', len(m))
for name, f in [('D3H', h), ('D3 R1', r1), ('D3 all', d3)]:
    hd = herding(f, name); print(name, 'same symbol among trading pairs', round(hd.pair_same_action_symbol_trading.mean(), 3), 'sessions with trading pairs', int(hd.trading_pairs.gt(0).sum()))
# day-1 buy amount per fill
tx = pd.read_sql_query('select agent_id,run_id,day_index,execution from transactions', db); tx['day_index'] = tx.day_index.astype(int)
e = tx.execution.map(json.loads); tx['gross'] = e.map(lambda x: float(x['gross'])); tx['st'] = e.map(lambda x: x['status'])
t3 = pd.read_csv(f'{D3}/16_Transactions.csv', usecols=['agent_id', 'run_id', 'day_index', 'execution']); e3 = t3.execution.map(json.loads)
t3['gross'] = e3.map(lambda x: float(x['gross'])); t3['st'] = e3.map(lambda x: x['status'])
for name, t in [('D3H', tx), ('D3 R1', t3[t3.run_id == 'R1']), ('D3 all', t3)]:
    f = t[(t.day_index == 0) & (t.st == 'FILLED')]; a = t[t.st == 'FILLED']
    print(name, 'day1 fills', len(f), 'mean gross', round(f.gross.mean()), '| all fills', len(a), 'mean gross', round(a.gross.mean()))
