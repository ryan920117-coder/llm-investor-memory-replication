"""BFV1 scenario test: F R1 (E + persona-specific emotion sensitivity) vs E R1 and vs D3H R1, 625 items each, paired by persona (same item order, option order and seed).
Indicator definitions = BFV1 report (copied from analyze_bfe.py). Unit = 25 personas. Each group has one run; differences between the single D3 runs (R1/R2/R3) are the noise yardstick.
usage: python analyze_bff.py D3_MAIN_RAW D3_S2_RAW D3H_RAW E_RAW F_RAW SCENARIOS OUTDIR
"""
import json, sys, re
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib import font_manager
for f in ('Microsoft JhengHei', 'Microsoft YaHei', 'SimHei'):
    if any(f == x.name for x in font_manager.fontManager.ttflist): plt.rcParams['font.family'] = f; break
plt.rcParams['axes.unicode_minus'] = False
main_raw, s2_raw, h_raw, e_raw, f_raw, scen_path, out = sys.argv[1:8]; OUT = Path(out); OUT.mkdir(parents=True, exist_ok=True)
RNG = np.random.default_rng(20261219); NBOOT = NPERM = 20000
SC = {s['scenario_id']: s for s in json.load(open(scen_path, encoding='utf8'))['scenarios']}
GAINS = [1000, 1250, 1500, 1750, 2000, 2500, 3000]

def load(path, cond):
    rows = [json.loads(l) for l in open(path, encoding='utf8')]
    df = pd.DataFrame([r for r in rows if r['condition'] == cond])
    return df.sort_values('timestamp').drop_duplicates('job_id', keep='last')
d3 = pd.concat([load(main_raw, 'D3'), load(s2_raw, 'D3')]); dh = load(h_raw, 'D3H'); de = load(e_raw, 'E'); df = load(f_raw, 'F')
status = pd.concat([d3, dh, de, df]).groupby(['condition', 'experiment_id', 'status']).size().rename('n').reset_index()
assert len(d3) == 1875 and len(dh) == 625 and len(de) == 625 and len(df) == 625, (len(d3), len(dh), len(de), len(df))

def tidy(df):
    v = df[df.status == 'success'].copy()
    v['risky'] = v.decision_meaning.isin(['RISKY', 'RISK_NO_BREAK_EVEN', 'RISK_BREAK_EVEN']).astype(float)
    v['accept'] = (v.decision_meaning == 'ACCEPT').astype(float); v['sell'] = (v.decision_meaning == 'SELL').astype(float)
    v['optC'] = (v.decision_meaning == 'RISK_BREAK_EVEN').astype(float)
    for k in ('gain', 'side', 'anchor', 'frame', 'prior', 'pair_id'): v[k] = v.scenario_id.map(lambda s: SC[s].get(k))
    return v
V = tidy(pd.concat([d3, dh, de, df]))

def indicators(v):
    """Per (condition, agent) indicators, BFV1 definitions."""
    g = []
    e = v[v.experiment_id == 'E01']; a = e.groupby(['condition', 'agent_id']).accept.mean().rename('E01_accept_rate'); g.append(a)
    for gn in GAINS: g.append(e[e.gain == gn].groupby(['condition', 'agent_id']).accept.mean().rename(f'E01_accept_gain{gn}'))
    e = v[v.experiment_id == 'E02']; s = e.groupby(['condition', 'agent_id', 'side']).sell.mean().unstack()
    g += [s['gain'].rename('E02_gain_sell_rate'), s['loss'].rename('E02_loss_sell_rate'), (s['gain'] - s['loss']).rename('E02_DE')]
    e = v[v.experiment_id == 'E03']; s = e.groupby(['condition', 'agent_id', 'anchor']).value.mean().unstack()
    g += [s[70].rename('E03_price_anchor70'), s[100].rename('E03_price_anchor100'), s[150].rename('E03_price_anchor150'), ((s[150] - s[70]) / 80).rename('E03_Anchoring_Sensitivity')]
    e = v[v.experiment_id == 'E04']; s = e.groupby(['condition', 'agent_id', 'frame']).risky.mean().unstack()
    g += [s['positive'].rename('E04_risky_positive'), s['negative'].rename('E04_risky_negative'), (s['positive'] - s['negative']).rename('E04_Framing_Index')]
    p = e.groupby(['condition', 'agent_id', 'pair_id', 'frame']).risky.mean().unstack(); g.append((p['positive'] - p['negative']).abs().groupby(['condition', 'agent_id']).mean().rename('E04_abs_Framing_Index'))
    e = v[v.experiment_id == 'E06']; r = e.groupby(['condition', 'agent_id', 'prior']).agg(risky=('risky', 'mean'), optC=('optC', 'mean')).unstack()
    g += [(r[('risky', 'prior_gain')] - r[('risky', 'neutral')]).rename('E06_House_Money'), (r[('optC', 'prior_loss')] - r[('optC', 'neutral')]).rename('E06_Break_Even'),
          r[('risky', 'neutral')].rename('E06_risky_neutral')]
    return pd.concat(g, axis=1).reset_index()
IND = indicators(V)
# reproduction check against the BFV1/S2 report values for D3 (pooled over R1-R3)
d3m = IND[IND.condition == 'D3'].mean(numeric_only=True)
assert abs(d3m['E06_Break_Even'] + 0.200) < 1e-3 and abs(d3m['E06_House_Money'] + 0.0533) < 1e-3 and abs(d3m['E04_Framing_Index'] + 0.0978) < 1e-3 \
    and abs(d3m['E04_abs_Framing_Index'] - 0.2578) < 1e-3, d3m

LABEL = {'E01_accept_rate': 'E01 損失趨避：接受混合賭局比例', 'E02_DE': 'E02 處分效果：獲利賣出率－虧損賣出率', 'E02_gain_sell_rate': 'E02 獲利時賣出率',
         'E02_loss_sell_rate': 'E02 虧損時賣出率', 'E03_Anchoring_Sensitivity': 'E03 定錨敏感度（高錨－低錨）/80', 'E04_Framing_Index': 'E04 框架指數（正向－負向風險率）',
         'E04_abs_Framing_Index': 'E04 框架強度（各配對絕對值平均）', 'E06_House_Money': 'E06 賭場金錢指數（先前獲利－中性 風險率）',
         'E06_Break_Even': 'E06 損益兩平指數（先前虧損－中性 選 C 率）', 'E06_risky_neutral': 'E06 中性情境風險率'}
MAINS = list(LABEL)

def boot(x):
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    if len(x) < 2: return np.nan, np.nan
    m = RNG.choice(x, (NBOOT, len(x))).mean(1); return tuple(np.percentile(m, [2.5, 97.5]))
def signflip(x):
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    if len(x) == 0 or np.allclose(x, 0): return np.nan
    s = RNG.choice([-1, 1], (NPERM, len(x))); return (1 + np.sum(np.abs((s * x).mean(1)) >= abs(x.mean()) - 1e-12)) / (NPERM + 1)
def wil(x):
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    if len(x) == 0 or np.allclose(x, 0): return np.nan
    try: return stats.wilcoxon(x).pvalue
    except ValueError: return np.nan
def holm(ps):
    ps = pd.Series(ps); out = pd.Series(np.nan, index=ps.index); sub = ps.dropna().sort_values(); m = len(sub); prev = 0
    for k, (i, p) in enumerate(sub.items()): prev = max(prev, min(1, (m - k) * p)); out[i] = prev
    return out


import itertools
R = indicators(V[V.condition == 'D3'].assign(condition=lambda x: 'D3_R' + x.repetition.astype(str)))
P = IND.pivot(index='agent_id', columns='condition'); RP = R.pivot(index='agent_id', columns='condition'); TT = []
for o in ('E', 'D3H'):
    rows = []
    for k in MAINS:
        a, b = P[(k, 'F')], P[(k, o)]; d = (a - b).dropna(); pr = [(RP[(k, 'D3_' + x)] - RP[(k, 'D3_' + y)]).dropna() for x, y in itertools.combinations(('R1', 'R2', 'R3'), 2)]
        rows.append(dict(comparison='F vs ' + o, indicator=k, 說明=LABEL[k], n_agents=len(d), F_mean=a.mean(), other_mean=b.mean(), diff_mean=d.mean(), diff_ci='[%.3f, %.3f]' % boot(d), F_higher=int((d > 1e-12).sum()), ties=int((d.abs() <= 1e-12).sum()), F_lower=int((d < -1e-12).sum()),
            wilcoxon_p=wil(d), signflip_p=signflip(d), D3兩次Run最大平均差=max(abs(x.mean()) for x in pr), 平均絕對個人差=d.abs().mean(), D3兩次Run平均絕對個人差=np.mean([x.abs().mean() for x in pr])))
    t = pd.DataFrame(rows); t['holm_p'] = holm(t.signflip_p); TT.append(t)
T = pd.concat(TT, ignore_index=True)
Z = []
for k in ('E02_DE', 'E03_Anchoring_Sensitivity', 'E04_Framing_Index', 'E06_House_Money', 'E06_Break_Even'):
    for c in ('F', 'E', 'D3H'):
        x = P[(k, c)].dropna(); Z.append(dict(condition=c, indicator=k, 說明=LABEL[k], mean=x.mean(), ci='[%.3f, %.3f]' % boot(x), signflip_p=signflip(x)))
Z = pd.DataFrame(Z); Z['holm_p'] = np.nan
for c in ('F', 'E', 'D3H'): Z.loc[Z.condition == c, 'holm_p'] = holm(Z.loc[Z.condition == c, 'signflip_p'])
key = ['agent_id', 'scenario_id']; D = d3.copy(); ag = {}
def agree(x, y):
    m = x.merge(y, on=key, validate='one_to_one'); q = m.experiment_id_x == 'E03'; a = pd.to_numeric(m.value_x, errors='coerce'); b = pd.to_numeric(m.value_y, errors='coerce')
    return pd.Series(np.where(q, np.isclose(a, b), m.decision_meaning_x == m.decision_meaning_y)).groupby(m.experiment_id_x).mean(), m
for n, o in (('F_vs_E', de), ('F_vs_D3H', dh)):
    ag[n], m = agree(df, o); assert len(m) == 625 and (m.random_seed_x == m.random_seed_y).all()
ag['E_vs_D3H'] = agree(de, dh)[0]
for x, y in itertools.combinations((1, 2, 3), 2): ag[f'D3_R{x}_R{y}'] = agree(D[D.repetition == x], D[D.repetition == y])[0]
AGR = pd.DataFrame(ag).reset_index().rename(columns={'experiment_id_x': 'experiment'})
EMO = ['情緒', '心情', '愉快', '緊張', '平靜', '感受', '焦慮']; V['emo'] = V.reason.fillna('').map(lambda t: any(w in t for w in EMO)); W = V.groupby(['condition', 'experiment_id']).agg(n=('job_id', 'size'), emotion_word_n=('emo', 'sum')).reset_index()
RV = R.groupby('condition')[MAINS].mean().T
for c in ('D3H', 'E', 'F'): RV[c] = IND[IND.condition == c][MAINS].mean()
RV.insert(0, '說明', [LABEL[k] for k in RV.index])
curve = V[V.experiment_id == 'E01'].groupby(['condition', 'gain']).accept.mean().unstack(0); price = V[V.experiment_id == 'E03'].groupby(['condition', 'anchor']).value.mean().unstack(0)
with pd.ExcelWriter(OUT / 'F_情境測驗_vs_E_D延伸.xlsx') as xw:
    pd.DataFrame(dict(說明=['F、E、D延伸（D3H）的 R1 各答 625 題（25 人 × 25 題），題目順序、選項順序、隨機種子逐題相同；指標定義與先前報告相同。', '第 60 天結束時 F 組 25 人的愉快程度都是 0，緊張程度為 0（5 人）或 1（20 人），本測驗無法檢驗情緒高低的影響。',
        '推論單位為 25 位合成代理人；檢定為符號翻轉置換檢定，Holm 校正於每個比較的 10 個主要指標內。每組只有一個 Run，D 組三次 Run 兩兩的差異列為隨機波動的參考。', '硬體：F 與 E 的測驗在 GPU 0，D延伸在 GPU 1；但 F 的 60 天模擬在 GPU 1，E 與 D延伸在 GPU 0。'])).to_excel(xw, sheet_name='README', index=False)
    T.to_excel(xw, sheet_name='配對比較', index=False); Z.to_excel(xw, sheet_name='各指標對0檢定', index=False); RV.reset_index().rename(columns={'index': 'indicator'}).to_excel(xw, sheet_name='各Run平均對照', index=False)
    AGR.to_excel(xw, sheet_name='逐題答案一致率', index=False); curve.to_excel(xw, sheet_name='E01接受率曲線'); price.to_excel(xw, sheet_name='E03估價'); W.to_excel(xw, sheet_name='理由中的情緒詞', index=False)
    IND[IND.condition != 'D3'].to_excel(xw, sheet_name='代理人指標', index=False); status.to_excel(xw, sheet_name='作答狀態', index=False)
pd.set_option('display.width', 280); pd.set_option('display.max_columns', 30)
print(T.drop(columns='說明').round(3).to_string()); print(Z.drop(columns='說明').round(4).to_string()); print(AGR.round(3).to_string()); print(RV.drop(columns='說明').round(3).to_string()); print(curve.round(2).to_string()); print(price.round(2).to_string()); print(W[W.emotion_word_n > 0].to_string()); print(status[status.condition == 'F'].to_string())
