"""Build the nominal daily OHLCV table used for the 60-trading-day price history shown to D3H agents.

Sources (same rules as the frozen market snapshot, market_v2.py):
  * days on/after 2026-07-17: the frozen snapshot bars themselves (exactly what agents already saw);
  * earlier ETF days: TEJ unadjusted CSV (OHLC) ;
  * earlier stock days: TWSE STOCK_DAY monthly JSON (OHLC);
  * volume (thousand shares): research.daily_price (alpha DB export), as in the snapshot.
Every pre-period stock bar is cross-checked: TWSE shares/1000 vs DB volume, and the DB adjusted/nominal ratio must be a step function.
"""
import csv, json, sys, hashlib, collections
from pathlib import Path
from decimal import Decimal as D

snap_p, etf_csv, twse_old, twse_new, db_csv, out_p = map(Path, sys.argv[1:7])
LOOKBACK = 60
m = json.loads(snap_p.read_text(encoding='utf-8-sig'))
codes = m['ids']; inst = m['instruments']; sim_days = m['days']
db = collections.defaultdict(dict)
for r in csv.DictReader(db_csv.open(encoding='utf8')): db[r['trade_date']][r['stock_id']] = r
cal = sorted(d for d in db if len(db[d]) == len(codes))
pre = [d for d in cal if d < sim_days[0]][-LOOKBACK:]
assert len(pre) == LOOKBACK, len(pre)
K = ('open_price', 'high_price', 'low_price', 'close_price')
etf = collections.defaultdict(dict)
for r in csv.DictReader(etf_csv.open(encoding='utf-8-sig')):
    if pre[0] <= r['trade_date'] < sim_days[0]: etf[r['trade_date']][r['stock_id']] = r
tw = collections.defaultdict(dict); hashes = {}
for folder in (twse_old, twse_new):
    for f in sorted(folder.glob('*.json')):
        hashes[f.name] = hashlib.sha256(f.read_bytes()).hexdigest()
        j = json.loads(f.read_text(encoding='utf-8-sig')); assert j['stat'] == 'OK'
        c = f.name[:4]
        for row in j['data']:
            y, mo, da = row[0].split('/'); day = f'{int(y)+1911}-{mo}-{da}'
            tw[day][c] = dict(zip(K, [v.replace(',', '') for v in row[3:7]]), shares=int(row[1].replace(',', '')))
bars = {}; checks = []
for d in pre:
    bars[d] = {}
    for c in codes:
        vol = int(db[d][c]['volume'])
        if inst[c] == 'STOCK':
            t = tw[d][c]; b = {k: t[k] for k in K}
            checks.append(dict(day=d, code=c, vol_db=vol, vol_twse=t['shares'] // 1000, ratio=float(D(db[d][c]['close_price']) / D(t['close_price']))))
        else:
            r = etf[d][c]; b = {k: r[k] for k in K}
            assert int(r['volume']) == vol, (d, c)
        b['volume'] = vol
        assert D(b['low_price']) <= min(D(b['open_price']), D(b['close_price'])) <= max(D(b['open_price']), D(b['close_price'])) <= D(b['high_price']), (d, c, b)
        bars[d][c] = b
for d in sim_days: bars[d] = m['bars'][d]
vol_mis = [x for x in checks if abs(x['vol_db'] - x['vol_twse']) > 1]
steps = collections.defaultdict(list)
for x in checks:
    s = steps[x['code']]
    if not s or abs(s[-1][1] - x['ratio']) > 2e-4: s.append((x['day'], round(x['ratio'], 4)))
out = dict(lookback=LOOKBACK, pre_days=pre, sim_days=sim_days, days=pre + sim_days, codes=codes, bars=bars,
           sources=dict(snapshot_sha256=hashlib.sha256(snap_p.read_bytes()).hexdigest(),
                        etf_unadjusted_sha256=hashlib.sha256(etf_csv.read_bytes()).hexdigest(),
                        db_export_sha256=hashlib.sha256(db_csv.read_bytes()).hexdigest(), twse_json_sha256=hashes),
           checks=dict(stock_volume_mismatch_gt1=vol_mis, stock_adj_ratio_steps=dict(steps)))
out_p.write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding='utf-8')
print('pre-period', pre[0], '->', pre[-1], len(pre), 'days; total', len(out['days']))
print('stock volume mismatches (>1k shares):', len(vol_mis), vol_mis[:3])
print('adjusted/nominal ratio steps (ex-dividend dates inside the lookback):', dict(steps))
