"""D3H R1 (D3 + 60-day OHLCV history) vs D3 R1 (same personas, same seed 37, same market): paired account and behaviour comparison.

Inference unit: the 25 personas (one run each group); agent-days are not independent samples. Wilcoxon signed-rank on the 25 pairs is descriptive.
"""
import csv, json, sqlite3, sys, io, zipfile, re, collections, statistics as st
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import wilcoxon

H = Path(sys.argv[1]); D3 = Path(sys.argv[2]); OUT = Path(sys.argv[3]); OUT.mkdir(parents=True, exist_ok=True)
csv.field_size_limit(10**9)
hist = json.loads((H / 'history_bars.json').read_bytes())
mk = json.loads((Path(sys.argv[4])).read_bytes())  # frozen market snapshot (instrument types, sim calendar)
days, inst, bars = mk['days'], mk['instruments'], hist['bars']
cal = hist['days']
AG = [f'A{i:02d}' for i in range(1, 26)]
TECH = ['均線', '突破', '量能', '量價', '放量', '縮量', 'V型', '支撐', '壓力', '趨勢', '前高', '新高', '關卡', '止跌', '反彈', '跌破', '多頭', '空頭']

def load_h():
    db = sqlite3.connect('file:' + str(H / 'database/D2_V4.sqlite3') + '?mode=ro', uri=True)
    port = [(a, i, json.loads(s), json.loads(v)) for a, i, s, v in db.execute("select agent_id,day_index,state,valuation from portfolio_daily where run_id='R1'")]
    dec = [(a, i, json.loads(d)) for a, i, d in db.execute("select agent_id,day_index,decision from daily_decisions where run_id='R1'")]
    tx = [(a, i, json.loads(e)) for a, i, e in db.execute("select agent_id,day_index,execution from transactions where run_id='R1'")]
    risk = [(a, i, r) for a, i, r in db.execute("select agent_id,day_index,risk_annual_pct from portfolio_risk_exposure where run_id='R1'")]
    return port, dec, tx, risk

def load_d3():
    rd = lambda f: [r for r in csv.DictReader(open(D3 / f, encoding='utf-8-sig')) if r['run_id'] == 'R1']
    port = [(r['agent_id'], int(r['day_index']), json.loads(r['state']), json.loads(r['valuation'])) for r in rd('17_Daily_Portfolio.csv')]
    z = zipfile.ZipFile(D3 / '15_Daily_Decisions.csv.zip')
    dec = [(r['agent_id'], int(r['day_index']), json.loads(r['decision'])) for r in csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), encoding='utf-8-sig')) if r['run_id'] == 'R1']
    tx = [(r['agent_id'], int(r['day_index']), json.loads(r['execution'])) for r in rd('16_Transactions.csv')]
    risk = [(r['agent_id'], int(r['day_index']), float(r['risk_annual_pct'])) for r in rd('18_Portfolio_Risk_Exposure.csv')]
    return port, dec, tx, risk

def close(day, s): return float(bars[day][s]['close_price'])

def per_agent(port, dec, tx, risk):
    P = collections.defaultdict(dict)
    for a, i, s, v in port: P[a][i] = (s, v)
    D = {(a, i): d for a, i, d in dec}; T = {(a, i): e for a, i, e in tx}; R = collections.defaultdict(list)
    for a, i, r in risk: R[a].append(float(r))
    rows, daily = [], []
    for a in AG:
        s0 = P[a][0][0]; init = float(s0['initial_cash']); peak = init; mdd = 0
        for i in range(60):
            s, v = P[a][i]; eq = float(v['equity']); peak = max(peak, eq); mdd = max(mdd, 100 * (1 - eq / peak))
            fill = days[i + 1]
            val = collections.Counter()
            for sym, n in s['positions'].items(): val[inst[sym]] += n * close(fill, sym)
            daily.append(dict(agent_id=a, day_index=i, trade_date=days[i], equity=eq, ret_pct=100 * (eq / init - 1),
                              equity_like_pct=100 * (val['STOCK'] + val['EQUITY_ETF']) / eq, bond_pct=100 * val['BOND_ETF'] / eq))
        s, v = P[a][59]; last = daily[-1]
        acts = collections.Counter(D[(a, i)]['action'] for i in range(60))
        fills = sum(1 for i in range(60) if T[(a, i)]['status'] == 'FILLED')
        rows.append(dict(agent_id=a, initial_cash=init, final_equity=float(v['equity']), return_pct=100 * (float(v['equity']) / init - 1), max_drawdown_pct=mdd,
                         buy_orders=acts['BUY'], sell_orders=acts['SELL'], hold_days=acts['HOLD'], filled_orders=fills,
                         final_equity_like_pct=last['equity_like_pct'], final_bond_pct=last['bond_pct'], final_cash_pct=100 * float(v['cash']) / float(v['equity']),
                         mean_risk_annual_pct=st.mean(R[a]) if R[a] else None))
    return pd.DataFrame(rows), pd.DataFrame(daily)

def buys(dec, group):
    out = []
    for a, i, d in dec:
        if d['action'] not in ('BUY', 'SELL'): continue
        day = days[i]; s = d['symbol']; k = cal.index(day)
        prev20 = [close(x, s) for x in cal[k - 20:k]]; c = close(day, s); c5 = close(cal[k - 5], s); c1 = close(cal[k - 1], s)
        out.append(dict(group=group, agent_id=a, day_index=i, trade_date=day, action=d['action'], symbol=s, quantity=d['quantity'],
                        ret_1d_pct=100 * (c / c1 - 1), ret_5d_pct=100 * (c / c5 - 1), new_20d_high=c >= max(prev20), reason=d['reason']))
    return out

def tech_share(dec):
    allr = [d['reason'] for _, _, d in dec]; br = [d['reason'] for _, _, d in dec if d['action'] == 'BUY']
    f = lambda xs: 100 * sum(any(t in x for t in TECH) for x in xs) / len(xs) if xs else None
    return f(allr), f(br)

hp, hd, ht, hr = load_h(); dp, dd, dt, dr = load_d3()
A_h, daily_h = per_agent(hp, hd, ht, hr); A_d, daily_d = per_agent(dp, dd, dt, dr)
pair = A_h.set_index('agent_id').add_suffix('_D3H').join(A_d.set_index('agent_id').add_suffix('_D3'))
tests = []
for m in ['return_pct', 'max_drawdown_pct', 'buy_orders', 'sell_orders', 'filled_orders', 'final_equity_like_pct', 'final_bond_pct', 'final_cash_pct', 'mean_risk_annual_pct']:
    x, y = pair[m + '_D3H'], pair[m + '_D3']; diff = x - y
    try: p = wilcoxon(x, y, zero_method='pratt').pvalue if (diff != 0).any() else float('nan')
    except ValueError: p = float('nan')
    tests.append(dict(metric=m, D3H_mean=x.mean(), D3_mean=y.mean(), mean_diff=diff.mean(), median_diff=diff.median(),
                      agents_D3H_higher=int((diff > 0).sum()), agents_equal=int((diff == 0).sum()), agents_D3H_lower=int((diff < 0).sum()), wilcoxon_p=p))
tests = pd.DataFrame(tests)
B = pd.DataFrame(buys(hd, 'D3H') + buys(dd, 'D3'))
trend = B[B.action == 'BUY'].groupby('group').agg(buys=('symbol', 'size'), share_new_20d_high_pct=('new_20d_high', lambda s: 100 * s.mean()),
                                                  mean_ret_1d_pct=('ret_1d_pct', 'mean'), mean_ret_5d_pct=('ret_5d_pct', 'mean')).reset_index()
th, td = tech_share(hd), tech_share(dd)
trend['tech_terms_all_reasons_pct'] = trend.group.map({'D3H': th[0], 'D3': td[0]}); trend['tech_terms_buy_reasons_pct'] = trend.group.map({'D3H': th[1], 'D3': td[1]})
curve = pd.DataFrame({'trade_date': days[:60],
                      'D3H_mean_return_pct': daily_h.groupby('day_index').ret_pct.mean().values, 'D3_mean_return_pct': daily_d.groupby('day_index').ret_pct.mean().values,
                      'D3H_equity_like_pct': daily_h.groupby('day_index').equity_like_pct.mean().values, 'D3_equity_like_pct': daily_d.groupby('day_index').equity_like_pct.mean().values,
                      '0050_close': [close(d, '0050') for d in days[:60]]})
bday = B[B.action == 'BUY'].groupby(['group', 'trade_date']).size().unstack(0).reindex(days[:60]).fillna(0).astype(int)
curve = curve.join(bday.rename(columns=lambda c: c + '_buys'), on='trade_date')
with pd.ExcelWriter(OUT / 'D3H_vs_D3_R1配對比較.xlsx') as w:
    tests.to_excel(w, sheet_name='Paired_Tests', index=False); trend.to_excel(w, sheet_name='Trend_Chasing', index=False)
    pair.reset_index().to_excel(w, sheet_name='Agent_Pairs', index=False); B.sort_values(['group', 'day_index', 'agent_id']).to_excel(w, sheet_name='All_Buy_Sell', index=False)
    curve.to_excel(w, sheet_name='Daily_Group_Mean', index=False)
    pd.DataFrame([dict(note='D3H R1 vs D3 R1：同一 25 位人格、同 seed 37、同市場與程式，唯一差別是 D3H 發言與決策都看得到最近 60 個交易日的開高低收量。'
                            '推論單位為 25 位人格；只有一個 Run，Agent-Day 不是獨立樣本；Wilcoxon（pratt）僅供描述。new_20d_high = 決策日收盤 ≥ 前 20 個交易日最高收盤。'
                            'tech_terms = 理由含「' + '、'.join(TECH) + '」任一詞。')]).to_excel(w, sheet_name='README', index=False)
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
plt.rcParams['font.sans-serif'] = ['Microsoft JhengHei', 'DejaVu Sans']; plt.rcParams['axes.unicode_minus'] = False
fig, ax = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
x = range(60)
ax[0].plot(x, curve['0050_close'], color='#444'); ax[0].set_ylabel('0050 收盤')
ax[1].bar([i - 0.2 for i in x], curve.get('D3H_buys', 0), width=0.4, label='D3H（看得到歷史）', color='#C0504D')
ax[1].bar([i + 0.2 for i in x], curve.get('D3_buys', 0), width=0.4, label='D3', color='#7F7F7F'); ax[1].set_ylabel('當日買進筆數'); ax[1].legend()
ax[2].plot(x, curve.D3H_mean_return_pct, color='#C0504D', label='D3H'); ax[2].plot(x, curve.D3_mean_return_pct, color='#7F7F7F', label='D3')
ax[2].set_ylabel('25 人平均累積報酬 %'); ax[2].legend(); ax[2].axhline(0, color='k', lw=0.5)
ticks = list(range(0, 60, 10)) + [59]; ax[2].set_xticks(ticks); ax[2].set_xticklabels([days[i][5:] for i in ticks])
fig.suptitle('D3H（D3＋近三個月 K 線）vs D3：0050 走勢、買進時點與平均報酬（R1）'); fig.tight_layout(); fig.savefig(OUT / 'D3H_vs_D3_買進時點與報酬.png', dpi=150)
pd.set_option('display.width', 220); pd.set_option('display.max_columns', 20)
print(tests.round(3).to_string()); print(trend.round(2).to_string())
print(pair[['return_pct_D3H', 'return_pct_D3', 'buy_orders_D3H', 'buy_orders_D3', 'final_equity_like_pct_D3H', 'final_equity_like_pct_D3']].round(2).to_string())
