# usage (from the repo root, after unzipping 03_trading/D3/15_Daily_Decisions.csv.zip and 03_trading/D3H/database/D2_V4.sqlite3.zip):
#   python 05_report/build/d3h_stats/d3h_text_stats.py 03_trading/D3 03_trading/D3H/database/D2_V4.sqlite3 03_trading/A/shared/market_snapshot/market.json
"""Read-only stats for adding D3H to report sections 3.1/3.3, using the same definitions as bf_pnlcheck.py and reports_d3.py.
Validation: recompute D3 (3 runs) from the exported CSVs and compare with the report's D3 numbers."""
import sys, json, sqlite3, csv
from decimal import Decimal as D
import pandas as pd
D3, DB, MK = sys.argv[1:4]
csv.field_size_limit(10**9)
m = json.load(open(MK, encoding='utf8')); days = m['days']; close = lambda d, s: D(m['bars'][d][s]['close_price'])
EDGES = [-1e9, -10, -5, -2, 0, 2, 5, 10, 20, 1e9]; LAB = ['<=-10%', '-10~-5%', '-5~-2%', '-2~0%', '0~2%', '2~5%', '5~10%', '10~20%', '>20%']
def bucket(x):
    for k in range(len(LAB)):
        if EDGES[k] < x <= EDGES[k + 1]: return LAB[k]
def analyse(acc):
    bk = {l: [0, 0] for l in LAB}; mg = []; ml = []; sells = 0
    for key, st in acc.items():
        assert sorted(st) == list(range(60))
        mx = mn = None
        for i in range(60):
            s = st[i]; d = days[i + 1]
            for sym, n in s['positions'].items():
                c = D(s['cost'].get(sym, '0'))
                if not n or c <= 0: continue
                pct = float((n * close(d, sym) / c - 1) * 100)
                mx = pct if mx is None else max(mx, pct); mn = pct if mn is None else min(mn, pct)
                if i < 59:
                    sold = D(st[i + 1]['cost'].get(sym, '0')) < c; b = bucket(pct); bk[b][0] += 1; bk[b][1] += int(sold)
            if i < 59:
                for sym in set(s['cost']) | set(st[i + 1]['cost']):
                    sells += int(D(st[i + 1]['cost'].get(sym, '0')) < D(s['cost'].get(sym, '0')))
        if mx is not None: mg.append(mx); ml.append(mn)
    return dict(buckets=[bk[l][0] for l in LAB], sold=[bk[l][1] for l in LAB], total=sum(v[0] for v in bk.values()),
                ge10=bk['10~20%'][0] + bk['>20%'][0], le5=bk['<=-10%'][0] + bk['-10~-5%'][0], sells=sells,
                acc_ge10=sum(x >= 10 for x in mg), acc_le5=sum(x <= -5 for x in ml), acc_hold=len(mg))
def repetition(dec):
    f = dec.sort_values(['agent_id', 'run_id', 'day_index']).copy()
    f['reason'] = f.decision.map(lambda x: json.loads(x).get('reason') or ''); f['action'] = f.decision.map(lambda x: json.loads(x).get('action'))
    f['prev_reason'] = f.groupby(['agent_id', 'run_id']).reason.shift(); f['prev_action'] = f.groupby(['agent_id', 'run_id']).action.shift()
    z = f[f.day_index > 0]; same = z.reason.eq(z.prev_reason); hh = z[(z.action == 'HOLD') & (z.prev_action == 'HOLD')]
    return dict(identical_pct=round(100 * same.mean(), 1), holdhold_identical_pct=round(100 * hh.reason.eq(hh.prev_reason).mean(), 1), n=len(z))
# ---- D3 validation (exported CSVs, 3 runs)
acc = {}
for r in csv.DictReader(open(f'{D3}/17_Daily_Portfolio.csv', encoding='utf-8-sig')):
    acc.setdefault((r['agent_id'], r['run_id']), {})[int(r['day_index'])] = json.loads(r['state'])
v = analyse(acc); print('D3 check', v['buckets'], 'expect [2, 161, 126, 96, 338, 1044, 1400, 786, 0]', 'sells', v['sells'])
dec = pd.read_csv(f'{D3}/15_Daily_Decisions.csv', dtype={'day_index': int}, usecols=['agent_id', 'run_id', 'day_index', 'decision'])
print('D3 repetition', repetition(dec), 'expect identical 13.2')
# ---- D3H
db = sqlite3.connect('file:' + DB + '?mode=ro', uri=True)
acc = {}
for a, rn, i, st in db.execute('select agent_id, run_id, day_index, state from portfolio_daily'): acc.setdefault((a, rn), {})[int(i)] = json.loads(st)
assert len(acc) == 25
h = analyse(acc); print('D3H', json.dumps(h))
dec = pd.read_sql_query('select agent_id, run_id, day_index, decision from daily_decisions', db); dec['day_index'] = dec.day_index.astype(int)
print('D3H repetition', repetition(dec))
acts = dec.decision.map(lambda x: json.loads(x).get('action'))
print('D3H actions day1', acts[dec.day_index == 0].value_counts().to_dict(), 'days2-60', acts[dec.day_index > 0].value_counts().to_dict())
