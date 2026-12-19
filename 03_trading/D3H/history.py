"""D3H: 60-trading-day daily OHLCV history (about three months) shown in both the post and the decision prompt.

User decision 2026-12-18: same as D3 (full memory + no-filter group chat) plus the recent price history,
"最近3個月" of daily open/high/low/close/volume for all 14 symbols; posts and decisions both see it; one run (R1) first.

history_bars.json (built locally by build_history.py, hashes of every source inside):
  * 2026-04-21 .. 2026-07-16 (60 trading days before the simulation): ETF OHLC from the TEJ unadjusted file,
    stock OHLC from TWSE STOCK_DAY, volume (thousand shares) from research.daily_price -- the same sources and rules
    as the frozen market snapshot;
  * 2026-07-17 .. 2026-10-14: the frozen snapshot bars themselves (checked equal at start, check()).
The window always ends at the decision day (whose bar the agent already sees in the same-day quote table) and never
contains a later day; nothing else in the prompt changes.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
HIST = json.loads((HERE / 'history_bars.json').read_bytes())
WINDOW = 60
KEY = '近三個月歷史行情（最近 60 個交易日，含決策日）'
NOTE = '各標的依日期由舊到新，每個交易日一段、以「;」分隔；每段依序為：日期（月/日，2026 年） 開 高 低 收 成交量（千股）。'
FIELDS = ('open_price', 'high_price', 'low_price', 'close_price')


def _px(s):
    s = str(s)
    return s.rstrip('0').rstrip('.') if '.' in s else s


def check(m):
    """The simulation part of the history must be the frozen snapshot, bar for bar."""
    assert HIST['codes'] == list(m['ids']) and HIST['sim_days'] == list(m['days']), 'history calendar differs from the snapshot'
    for d in m['days']:
        for c in m['ids']:
            a, b = HIST['bars'][d][c], m['bars'][d][c]
            assert all(str(a[k]) == str(b[k]) for k in FIELDS) and int(a['volume']) == int(b['volume']), ('history bar differs', d, c)
    days = HIST['days']
    assert days == sorted(days) and len(set(days)) == len(days) and days.index(m['days'][0]) >= WINDOW - 1


def window(day):
    days = HIST['days']
    k = days.index(day)
    win = days[k - WINDOW + 1:k + 1]
    assert len(win) == WINDOW and win[-1] == day and all(d <= day for d in win), ('history window', day)
    return win


def block(day):
    win = window(day)
    out = {'欄位說明': NOTE}
    for c in HIST['codes']:
        out[c] = ';'.join('%s/%s %s %s' % (d[5:7], d[8:10], ' '.join(_px(HIST['bars'][d][c][f]) for f in FIELDS), HIST['bars'][d][c]['volume'])
                          for d in win)
    return {KEY: out}
