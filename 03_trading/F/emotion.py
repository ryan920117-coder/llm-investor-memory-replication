"""F group: E + individual sensitivity. Everything of E is kept (same inputs, constants, decay, wording); only the two gains differ by persona.

F (user 2026-12-19: 「現在用 GPU 1」, 「一樣看的到歷史價格跟k線」; one addition only, frozen before the run):
  * g_V(agent) = 2 ** ((mean25(損失容忍度) - 損失容忍度) / 2)      multiplies K_V
  * g_A(agent) = 2 ** ((mean25(短期波動容忍度) - 短期波動容忍度) / 2)  multiplies K_A
  * two points less tolerance = twice the sensitivity; the geometric mean over the 25 personas is exactly 1, so the group-level scale stays E's;
  * gains and losses are still symmetric for every agent; the scores are the frozen persona control values already in agent_input (not questionnaire
    answers, not RPI); the sensitivity itself is never shown in a prompt.
E text follows.

E group: D3H + a rule-based short-term emotion state shown in both the post and the decision prompt.

User decision 2026-12-19: 「就執行E 不用對照組 然後其餘規格都跟D3H一致 可以看到K線跟歷史價格」.
Design agreed in chat the same day (frozen in emotion_spec.json before the run; nothing is tuned after seeing results):
  * two states only: 愉快程度 (valence, -3..+3) and 緊張程度 (arousal, 0..6);
  * each trading day t (close of day t-1 -> close of day t, the bar the agent sees on decision day t) records only NEW events:
      p_t  = account equity change of day t / equity at the close of day t-1  (all new price gains/losses, fees included)
      m_t  = 0050 adjusted return of day t x cash share of the account at the close of day t  (move missed with uninvested cash)
      dd_t = drawdown from the highest account value of the last 20 trading days; only its increase counts (ddu_t)
      r_t  = realized P&L confirmed by a sale on day t / equity at the close of day t-1  (recorded, weight 0 in this design)
  * valence event v_t = p_t - W_M * m_t ; arousal event a_t = |p_t| + W_M * |m_t| + ddu_t
    (gains and losses move valence symmetrically; omission counts half, W_M = 0.5)
  * V_t = clip(D * V_{t-1} + K_V * v_t, -3, 3) ; A_t = clip(D * A_{t-1} + K_A * a_t, 0, 6) ; D = 0.5 ** (1/3) (half-life 3 trading days)
  * K_V, K_A: calibrated only on the 60 trading days BEFORE the simulation (2026-04-21 .. 07-16), for a hypothetical account fully
    invested in 0050, so that the 90th percentile of |V| is 2 and of A is 4 (two thirds of each scale); same values for all 25 agents.
  * the prompt shows the rounded integers with fixed words; no cause, no action word, no bias term.
Decision day 0 has no completed trading day yet: 愉快程度 0, 緊張程度 0.
"""
import csv, json, math
from pathlib import Path
import history

HERE = Path(__file__).resolve().parent
KEY = '目前情緒狀態'
NOTE = '依你的帳戶損益與市場近期變化整理出的你目前的感受。'
HALF_LIFE = 3
D = 0.5 ** (1 / HALF_LIFE)
W_M = 0.5
DD_WINDOW = 20
TARGET_V, TARGET_A, QT = 2.0, 4.0, 0.9
V_RANGE, A_RANGE = (-3, 3), (0, 6)
MARKET = '0050'
V_WORDS = {-3: '相當不愉快', -2: '不愉快', -1: '略感不愉快', 0: '平常', 1: '略感愉快', 2: '愉快', 3: '相當愉快'}
A_WORDS = {0: '平靜', 1: '大致平靜', 2: '略感緊張', 3: '有些緊張', 4: '緊張', 5: '相當緊張', 6: '非常緊張'}

_ADJ = None
def adj():
    global _ADJ
    if _ADJ is None:
        _ADJ = {r['date']: float(r['adjusted_close']) for r in csv.DictReader(open(HERE / 'adjusted_prices.csv', encoding='utf8')) if r['symbol'] == MARKET}
    return _ADJ

def prev_day(day):
    ds = sorted(adj()); k = ds.index(day); assert k > 0, day; return ds[k - 1]

def mret(day): a = adj(); return a[day] / a[prev_day(day)] - 1

def quantile(xs, q):
    s = sorted(xs); h = (len(s) - 1) * q; lo = math.floor(h); return s[lo] + (s[min(lo + 1, len(s) - 1)] - s[lo]) * (h - lo)

def _step(V, A, v, a, kv, ka, clip=True):
    V = D * V + kv * v; A = D * A + ka * a
    if clip: V = min(max(V, V_RANGE[0]), V_RANGE[1]); A = min(max(A, A_RANGE[0]), A_RANGE[1])
    return V, A

def _dd_up(Q, t, dd_prev):
    hi = max(Q[max(0, t - DD_WINDOW + 1):t + 1]); dd = 1 - Q[t] / hi
    return dd, max(0.0, dd - dd_prev)

def calibrate():
    """K_V, K_A from the 60 pre-simulation days only (hypothetical account fully invested in 0050, no clipping)."""
    pre = history.HIST['days'][:history.WINDOW]
    assert pre[-1] < history.HIST['sim_days'][0]
    rets = [mret(d) for d in pre]; Q = [1.0]
    for r in rets: Q.append(Q[-1] * (1 + r))
    V = A = 0.0; dd = 0.0; vs, as_ = [], []
    for t, r in enumerate(rets, 1):
        dd, ddu = _dd_up(Q, t, dd)
        V, A = _step(V, A, r, abs(r) + ddu, 1.0, 1.0, clip=False); vs.append(abs(V)); as_.append(A)
    return dict(K_V=TARGET_V / quantile(vs, QT), K_A=TARGET_A / quantile(as_, QT), pre_days=[pre[0], pre[-1]], n_returns=len(rets),
                p90_abs_V_unit=quantile(vs, QT), p90_A_unit=quantile(as_, QT))

SPEC = json.loads((HERE / 'emotion_spec.json').read_bytes())
_CAL = calibrate()
assert abs(_CAL['K_V'] - SPEC['K_V']) < 1e-9 * SPEC['K_V'] and abs(_CAL['K_A'] - SPEC['K_A']) < 1e-9 * SPEC['K_A'], 'emotion calibration differs from emotion_spec.json'
assert SPEC['half_life_days'] == HALF_LIFE and SPEC['W_M'] == W_M and SPEC['dd_window'] == DD_WINDOW and SPEC['V_words'] == {str(k): v for k, v in V_WORDS.items()} \
    and SPEC['A_words'] == {str(k): v for k, v in A_WORDS.items()} and SPEC['note'] == NOTE and SPEC['key'] == KEY
K_V, K_A = SPEC['K_V'], SPEC['K_A']

TRAITS, TRAIT_V, TRAIT_A, TRAIT_STEP = '風險特質控制值（1 至 5 分）', '損失容忍度', '短期波動容忍度', 2.0
def sensitivity():
    """F: per-agent multipliers of K_V and K_A from the frozen persona control values of all 25 agents."""
    t = {a: x[TRAITS] for a, x in json.loads((HERE / 'trading_input_from_workbook.json').read_bytes()).items()}; assert len(t) == 25
    mv, ma = (sum(x[k] for x in t.values()) / 25 for k in (TRAIT_V, TRAIT_A))
    return {a: dict(loss_tolerance=x[TRAIT_V], volatility_tolerance=x[TRAIT_A], g_V=2 ** ((mv - x[TRAIT_V]) / TRAIT_STEP), g_A=2 ** ((ma - x[TRAIT_A]) / TRAIT_STEP)) for a, x in sorted(t.items())}
SENS = sensitivity()
assert sorted(SENS) == sorted(SPEC['sensitivity']['agents']) and all(abs(SENS[a][k] - SPEC['sensitivity']['agents'][a][k]) < 1e-9 for a in SENS for k in SENS[a]), 'sensitivity differs from emotion_spec.json'

def rnd(x): return int(math.floor(abs(x) + 0.5)) * (1 if x >= 0 else -1)

def compute(events, states, days, i, aid):
    """Emotion on decision day i from the agent's own records of days < i (fills up to the close of day i) and 0050 up to day i."""
    assert [e['day_index'] for e in events] == list(range(i)) and len(states) == i
    rows = []; V = A = 0.0; g = SENS[aid]; kv, ka = K_V * g['g_V'], K_A * g['g_A']
    if i:
        Q = [float(events[0]['equity_before'])] + [float(e['equity_after']) for e in events]; dd = 0.0
        for t in range(1, i + 1):
            e = events[t - 1]; eb = float(e['equity_before'])
            assert abs(eb - Q[t - 1]) < 1e-6 * max(1.0, eb), ('equity chain', t)
            p = float(e['equity_change']) / eb
            cash = float(states[t - 1]['cash']); c = cash / Q[t]
            r50 = mret(days[t]); m = r50 * c
            dd, ddu = _dd_up(Q, t, dd)
            r = float(e['realized_pnl'] or 0) / eb
            v = p - W_M * m; a = abs(p) + W_M * abs(m) + ddu
            V, A = _step(V, A, v, a, kv, ka)
            rows.append(dict(t=t, day=days[t], p=p, cash_share=c, r0050=r50, m=m, drawdown=dd, dd_up=ddu, realized=r, v=v, a=a, V=V, A=A))
    return dict(decision_day=days[i], i=i, agent_id=aid, g_V=g['g_V'], g_A=g['g_A'], V=V, A=A, V_int=rnd(V), A_int=rnd(A), rows=rows)

def block(st):
    v, a = st['V_int'], st['A_int']
    return {KEY: {'說明': NOTE, '愉快程度': '%+d（%s；範圍 -3 至 +3）' % (v, V_WORDS[v]) if v else '0（%s；範圍 -3 至 +3）' % V_WORDS[0],
                  '緊張程度': '%d（%s；範圍 0 至 6）' % (a, A_WORDS[a])}}
