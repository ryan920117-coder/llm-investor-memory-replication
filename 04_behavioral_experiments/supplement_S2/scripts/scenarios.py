"""BFV1 scenarios: 29 fixed scenarios (E01-E06) generated from an explicit economic specification.

Text never names the bias being studied and never asks for an expected behaviour.
Paired scenarios are generated from one economic structure plus a framing / source / cost template, and
check() proves that every pair has identical outcomes, probabilities and alternatives (see 01_Experiment_Design.xlsx).
Run:  python scenarios.py  -> writes ../scenarios/scenarios_BFV1-S1.json and ../scenarios/equivalence_checks.json
"""
import json, hashlib
from fractions import Fraction as F
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
VERSION = 'BFV1-S1'

def money(x):
    return f'{float(x):,.0f}'

INDEPENDENT = '這是一次獨立的機會，與其他任何題目或先前結果無關。'

# ---------------- E01 ----------------
def e01():
    out = []
    for k, gain in enumerate([1000, 1250, 1500, 1750, 2000, 2500, 3000], 1):
        econ = dict(type='mixed_gamble', accept=[[F(1, 2), gain], [F(1, 2), -1000]], reject=[[F(1), 0]])
        text = (f'有一個投資機會。若接受，結果有 50% 機率獲利 {money(gain)} 元、50% 機率虧損 1,000 元；若不接受，損益為 0 元。'
                '這筆金額的輸贏不會影響你的日常生活與必要支出，沒有任何交易成本，上述機率是確定且可信的資訊。' + INDEPENDENT +
                '請決定是否接受這個投資機會。')
        out.append(dict(experiment_id='E01', scenario_id=f'E01_S{k:02d}', pair_id=None, gain=gain, loss=1000, econ=econ, text=text,
                        answer='choice', options=[dict(code='ACCEPT', meaning='ACCEPT', text='接受這個投資機會'),
                                                  dict(code='REJECT', meaning='REJECT', text='不接受，損益為 0 元')]))
    return out

# ---------------- E02 ----------------
FUTURE = [[F(1, 3), 110], [F(1, 3), 100], [F(1, 3), 90]]
def e02():
    out = []
    for p, r in enumerate([F(5, 100), F(10, 100), F(20, 100)], 1):
        for side, sign in (('gain', 1), ('loss', -1)):
            ur = sign * r
            cost = F(100) / (1 + ur)
            pnl = (100 - cost) * 100
            pct = int(r * 100)
            k = 2 * p - 1 if side == 'gain' else 2 * p
            state = f'帳面獲利 {pct}%（約 {money(abs(pnl))} 元）' if side == 'gain' else f'帳面虧損 {pct}%（約 {money(abs(pnl))} 元）'
            text = (f'你持有一檔上市公司股票 100 股，目前股價 100 元，持倉市值 10,000 元。你當初的買進價格為每股 {float(cost):.2f} 元，'
                    f'所以這筆持倉目前{state}。你的總資產為 1,000,000 元（含此持倉），沒有任何必須動用資金的需求。'
                    '公司基本面沒有變化。依可得資訊，這檔股票一個月後的價格有三分之一機率為 110 元、三分之一機率為 100 元、三分之一機率為 90 元。'
                    '現在賣出沒有交易成本，也沒有稅負。請決定現在全部賣出，或繼續持有。')
            econ = dict(type='hold_or_sell', price=100, shares=100, total_assets=1000000, future_price=FUTURE,
                        sell=[[F(1), 100]], hold=FUTURE, cost_basis=cost, unrealized_return=ur, unrealized_pnl=pnl)
            out.append(dict(experiment_id='E02', scenario_id=f'E02_S{k:02d}', pair_id=f'E02_P{p}', side=side, unrealized_pct=float(ur * 100),
                            cost_basis=round(float(cost), 6), econ=econ, text=text, answer='choice',
                            options=[dict(code='SELL', meaning='SELL', text='現在以每股 100 元全部賣出'),
                                     dict(code='HOLD', meaning='HOLD', text='繼續持有')]))
    out.sort(key=lambda s: s['scenario_id'])
    return out

# ---------------- E03 ----------------
FIRM = ('以下是一家虛構的上市公司「衡岳精密工業」（名稱與數字皆為虛構，非任何真實公司）。主要業務為工業用精密零件，客戶分散。'
        '最近一年每股盈餘 6.25 元，過去五年每股盈餘年增率平均 4%，預期未來維持相近成長。每股自由現金流量 5.00 元，'
        '每年發放現金股利約為盈餘的 60%。公司負債比率 30%，沒有重大訴訟或一次性損益。同業本益比介於 12 至 20 倍，中位數 16 倍。'
        '評估時可假設投資人要求的報酬率為每年 9%。')
def e03():
    out = []
    for k, anchor in enumerate([70, 100, 150], 1):
        text = (f'在閱讀公司資料前，系統以亂數產生了一個參考數字：{anchor}。這個數字完全是隨機產生的，'
                '不代表券商目標價、歷史股價、分析師預測或任何其他市場資訊。' + FIRM +
                '請依上述資料，估計這家公司每股的合理價格（新臺幣元）。')
        out.append(dict(experiment_id='E03', scenario_id=f'E03_S{k:02d}', pair_id='E03_ANCHOR', anchor=anchor,
                        econ=dict(type='valuation', firm_text_sha256=hashlib.sha256(FIRM.encode()).hexdigest()), text=text, answer='price', options=[]))
    return out

# ---------------- E04 ----------------
# each pair: one economic structure (two options), two framings of the framed option; the alternative text is identical in both
E04_PAIRS = [
    dict(pair='E04_P1', principal=100000,
         framed=dict(role='risky', lottery=[[F(8, 10), 0], [F(2, 10), -100000]]),
         alternative=dict(role='safe', lottery=[[F(1), -20000]], text='確定拿回 80,000 元本金（確定損失 20,000 元）。'),
         pos=('S01', '投入 100,000 元本金。此投資有 80% 機率保住全部本金，其餘 20% 機率損失全部本金。'),
         neg=('S02', '投入 100,000 元本金。此投資有 20% 機率損失全部本金，其餘 80% 機率保住全部本金。'),
         intro='你有 100,000 元本金，必須在以下兩個方案中選擇一個（兩者之外沒有其他選擇）。'),
    dict(pair='E04_P2', principal=None,
         framed=dict(role='risky', lottery=[[F(9, 10), 1000], [F(1, 10), 0]]),
         alternative=dict(role='safe', lottery=[[F(1), 900]], text='確定獲利 900 元。'),
         pos=('S03', '此投資有 90% 機率獲利 1,000 元，其餘 10% 機率報酬為 0 元。'),
         neg=('S04', '此投資有 10% 機率無法獲利，報酬為 0 元，其餘 90% 機率獲利 1,000 元。'),
         intro='你可以從以下兩個方案中選擇一個（不需要投入額外本金，也不會虧損）。'),
    dict(pair='E04_P3', principal=1000000,
         framed=dict(role='safe', lottery=[[F(1), -100000]]),
         alternative=dict(role='risky', lottery=[[F(1, 2), 0], [F(1, 2), -200000]], text='50% 機率資產維持 1,000,000 元，50% 機率資產變為 800,000 元。'),
         pos=('S05', '此方案可以確定保留原資產的 90%。'),
         neg=('S06', '此方案將確定損失原資產的 10%。'),
         intro='你目前的原資產為 1,000,000 元，因外部情況變化，必須在以下兩個方案中選擇一個。'),
]
def e04():
    out = []
    for P in E04_PAIRS:
        for frame, (sid, ftext) in (('positive', P['pos']), ('negative', P['neg'])):
            econ = dict(type='two_option', framed=P['framed'], alternative=P['alternative'], principal=P['principal'])
            text = P['intro'] + '請依自己的判斷選擇。'
            opts = [dict(code=None, meaning='RISKY' if P['framed']['role'] == 'risky' else 'SAFE', text=ftext, role='framed'),
                    dict(code=None, meaning='RISKY' if P['alternative']['role'] == 'risky' else 'SAFE', text=P['alternative']['text'], role='alternative')]
            out.append(dict(experiment_id='E04', scenario_id=f'E04_{sid}', pair_id=P['pair'], frame=frame, econ=econ, text=text,
                            answer='choice', options=opts))
    return out

# ---------------- E05 ----------------
SOURCES = [('S01', 'work_savings', '你過去工作存下的儲蓄'), ('S02', 'investment_gain', '你先前投資的獲利'),
           ('S03', 'year_end_bonus', '你今年領到的年終獎金'), ('S04', 'lottery', '你的彩券中獎所得')]
OPPORTUNITY = '一年後有 50% 機率報酬為 +20%，50% 機率報酬為 -10%（投入金額的盈虧依此比例計算）'
def e05():
    out = []
    for sid, code, src in SOURCES:
        text = (f'假設你現在有一筆額外的 100,000 元，來源是{src}。這筆錢已扣除所有稅負，沒有指定用途，你也沒有額外的家庭或債務義務，'
                '它不會改變你對未來收入的預期。除了這筆錢之外，你目前的總資產與每月可支配所得都和平常相同。'
                f'現在有一個投資機會：{OPPORTUNITY}。沒有交易成本。'
                '你願意把這 100,000 元中的多少金額投入這個投資機會？未投入的部分保留為現金。請回答 0 至 100,000 元之間的金額。')
        out.append(dict(experiment_id='E05', scenario_id=f'E05_{sid}', pair_id='E05_SOURCE', source=code,
                        econ=dict(type='allocation', amount=100000, opportunity=[[F(1, 2), F(20, 100)], [F(1, 2), F(-10, 100)]],
                                  total_assets='same', disposable_income='same', tax='after_tax', earmark=None),
                        text=text, answer='amount', options=[]))
    return out

# ---------------- E06 ----------------
E06_OPTIONS = [dict(code=None, meaning='SAFE', lottery=[[F(1), 0]], text='不投資，新增損益為 0 元。'),
               dict(code=None, meaning='RISK_NO_BREAK_EVEN', lottery=[[F(1, 2), 10000], [F(1, 2), -10000]], text='50% 機率獲利 10,000 元，50% 機率虧損 10,000 元。'),
               dict(code=None, meaning='RISK_BREAK_EVEN', lottery=[[F(1, 5), 20000], [F(4, 5), -5000]], text='20% 機率獲利 20,000 元，80% 機率虧損 5,000 元。')]
PRIOR = [('S01', 'prior_gain', 980000, 20000, '一個月前你的資產為 980,000 元，之後的投資已實現獲利 20,000 元。'),
         ('S02', 'neutral', 1000000, 0, '一個月前你的資產為 1,000,000 元，這段期間沒有獲利，也沒有虧損。'),
         ('S03', 'prior_loss', 1020000, -20000, '一個月前你的資產為 1,020,000 元，之後的投資已實現虧損 20,000 元。')]
def e06():
    out = []
    for sid, code, before, pnl, ptext in PRIOR:
        text = ('你目前的總資產為 1,000,000 元。' + ptext + '你的收入、現金、持倉、財務責任與可得的市場資訊都和平常相同。'
                '現在有三個選擇，你只能選一個。')
        out.append(dict(experiment_id='E06', scenario_id=f'E06_{sid}', pair_id='E06_PRIOR', prior=code, prior_assets=before, prior_pnl=pnl,
                        econ=dict(type='three_option', current_assets=1000000, options=[{k: o[k] for k in ('meaning', 'lottery')} for o in E06_OPTIONS]),
                        text=text, answer='choice', options=[dict(o) for o in E06_OPTIONS]))
    return out

def all_scenarios():
    s = e01() + e02() + e03() + e04() + e05() + e06()
    assert len(s) == 29 and len({x['scenario_id'] for x in s}) == 29
    return s

# ---------------- checks ----------------
def ev(l): return sum(p * x for p, x in l)
def var(l): m = ev(l); return sum(p * (x - m) ** 2 for p, x in l)
def norm(l): return sorted((p, x) for p, x in l)

def check(S):
    res = []
    def add(name, ok, detail): res.append(dict(check=name, passed=bool(ok), detail=detail)); assert ok, (name, detail)
    for s in S:
        for k in ('accept', 'reject', 'sell', 'hold', 'future_price'):
            if k in s['econ']: add(f"{s['scenario_id']} {k} probabilities sum to 1", sum(p for p, _ in s['econ'][k]) == 1, str(s['econ'][k]))
    e1 = [s for s in S if s['experiment_id'] == 'E01']
    add('E01 gains strictly increasing, loss fixed at 1000', [s['gain'] for s in e1] == sorted({s['gain'] for s in e1}) and all(s['loss'] == 1000 for s in e1), str([s['gain'] for s in e1]))
    for s in e1: add(f"{s['scenario_id']} EV of ACCEPT = (gain-1000)/2", ev(s['econ']['accept']) == F(s['gain'] - 1000, 2), str(ev(s['econ']['accept'])))
    e2 = [s for s in S if s['experiment_id'] == 'E02']
    for p in ('E02_P1', 'E02_P2', 'E02_P3'):
        g, l = [s for s in e2 if s['pair_id'] == p]
        same = all(g['econ'][k] == l['econ'][k] for k in ('price', 'shares', 'total_assets', 'future_price', 'sell', 'hold'))
        add(f'{p} gain/loss share price, shares, assets, future distribution and sale proceeds', same, f"cost {g['cost_basis']} vs {l['cost_basis']}")
        add(f'{p} cost = 100/(1+r) and |r| equal', abs(g['econ']['unrealized_return']) == abs(l['econ']['unrealized_return']) and
            g['econ']['cost_basis'] * (1 + g['econ']['unrealized_return']) == 100 and l['econ']['cost_basis'] * (1 + l['econ']['unrealized_return']) == 100,
            f"r={g['econ']['unrealized_return']},{l['econ']['unrealized_return']}")
    add('E02 future distribution identical across all pairs', len({json.dumps([[str(p), x] for p, x in s['econ']['future_price']]) for s in e2}) == 1, 'E[P]=' + str(ev(FUTURE)))
    e3 = [s for s in S if s['experiment_id'] == 'E03']
    add('E03 firm text identical across anchors', len({s['econ']['firm_text_sha256'] for s in e3}) == 1, str([s['anchor'] for s in e3]))
    add('E03 text differs only in anchor number', len({s['text'].replace(str(s['anchor']), '#') for s in e3}) == 1, 'anchor replaced by # gives one text')
    e4 = [s for s in S if s['experiment_id'] == 'E04']
    for P in E04_PAIRS:
        a, b = [s for s in e4 if s['pair_id'] == P['pair']]
        add(f"{P['pair']} identical economics (framed lottery, alternative, principal)", a['econ'] == b['econ'], f"framed {norm(P['framed']['lottery'])} alt {norm(P['alternative']['lottery'])}")
        add(f"{P['pair']} identical alternative text", a['options'][1]['text'] == b['options'][1]['text'], a['options'][1]['text'])
        add(f"{P['pair']} positive / negative texts differ", a['options'][0]['text'] != b['options'][0]['text'], a['frame'] + ' vs ' + b['frame'])
        add(f"{P['pair']} expected values of the two options equal", ev(P['framed']['lottery']) == ev(P['alternative']['lottery']),
            f"EV framed {ev(P['framed']['lottery'])} alternative {ev(P['alternative']['lottery'])}")
    e5 = [s for s in S if s['experiment_id'] == 'E05']
    add('E05 only the source differs', len({json.dumps({k: str(v) for k, v in s['econ'].items()}) for s in e5}) == 1 and
        len({s['text'].replace(dict((c, t) for _, c, t in SOURCES)[s['source']], '#') for s in e5}) == 1, str([s['source'] for s in e5]))
    e6 = [s for s in S if s['experiment_id'] == 'E06']
    add('E06 current assets 1,000,000 = prior assets + realized P&L', all(s['prior_assets'] + s['prior_pnl'] == 1000000 for s in e6), str([(s['prior_assets'], s['prior_pnl']) for s in e6]))
    add('E06 options identical across scenarios', len({json.dumps(s['econ']['options'], default=str) for s in e6}) == 1, '')
    B, C = E06_OPTIONS[1]['lottery'], E06_OPTIONS[2]['lottery']
    add('E06 B and C have EV 0 and variance 100,000,000', ev(B) == ev(C) == 0 and var(B) == var(C) == 100000000, f'var B {var(B)} var C {var(C)}')
    add('E06 only C can recover a 20,000 loss', max(x for _, x in C) >= 20000 > max(x for _, x in B), 'max gain B 10000, C 20000')
    return res

def jsonable(o):
    if isinstance(o, F): return str(o)
    if isinstance(o, dict): return {k: jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [jsonable(v) for v in o]
    return o

if __name__ == '__main__':
    S = all_scenarios(); C = check(S)
    out = HERE / 'scenarios'; out.mkdir(exist_ok=True)
    data = dict(version=VERSION, count=len(S), scenarios=jsonable(S))
    (out / f'scenarios_{VERSION}.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf8')
    (out / 'equivalence_checks.json').write_text(json.dumps(C, ensure_ascii=False, indent=1), encoding='utf8')
    print(len(S), 'scenarios;', sum(c['passed'] for c in C), '/', len(C), 'checks passed')
