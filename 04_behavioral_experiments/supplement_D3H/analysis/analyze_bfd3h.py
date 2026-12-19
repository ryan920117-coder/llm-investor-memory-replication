"""BFV1 scenario test: D3H (R1, 625 items) vs the whole D3 condition (R1-R3, 1,875 items), paired by persona.

Indicators are computed with the BFV1 analysis definitions (analyze.py e01-e06, analyze_supp.py): per agent, the mean over all of that
agent's valid answers (D3: three repetitions pooled, as in the BFV1 report; D3H: one repetition). Inference unit = 25 personas;
paired difference D3H - D3; Wilcoxon signed-rank, sign-flip permutation, bootstrap CI; Holm within the family of indicators.
D3 R1/R2/R3 group means are listed to show the run-to-run variation of one repetition.
usage: python analyze_bfd3h.py D3_MAIN_RAW D3_S2_RAW D3H_RAW SCENARIOS OUTDIR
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
main_raw, s2_raw, h_raw, scen_path, out = sys.argv[1:6]; OUT = Path(out); OUT.mkdir(parents=True, exist_ok=True)
RNG = np.random.default_rng(20261219); NBOOT = NPERM = 20000
SC = {s['scenario_id']: s for s in json.load(open(scen_path, encoding='utf8'))['scenarios']}
GAINS = [1000, 1250, 1500, 1750, 2000, 2500, 3000]

def load(path, cond):
    rows = [json.loads(l) for l in open(path, encoding='utf8')]
    df = pd.DataFrame([r for r in rows if r['condition'] == cond])
    return df.sort_values('timestamp').drop_duplicates('job_id', keep='last')
d3 = pd.concat([load(main_raw, 'D3'), load(s2_raw, 'D3')]); dh = load(h_raw, 'D3H')
status = pd.concat([d3, dh]).groupby(['condition', 'experiment_id', 'status']).size().rename('n').reset_index()
assert len(d3) == 1875 and len(dh) == 625, (len(d3), len(dh))

def tidy(df):
    v = df[df.status == 'success'].copy()
    v['risky'] = v.decision_meaning.isin(['RISKY', 'RISK_NO_BREAK_EVEN', 'RISK_BREAK_EVEN']).astype(float)
    v['accept'] = (v.decision_meaning == 'ACCEPT').astype(float); v['sell'] = (v.decision_meaning == 'SELL').astype(float)
    v['optC'] = (v.decision_meaning == 'RISK_BREAK_EVEN').astype(float)
    for k in ('gain', 'side', 'anchor', 'frame', 'prior', 'pair_id'): v[k] = v.scenario_id.map(lambda s: SC[s].get(k))
    return v
V = tidy(pd.concat([d3, dh]))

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

P = IND.pivot(index='agent_id', columns='condition')
rows = []
for k in MAINS:
    a, b = P[(k, 'D3H')], P[(k, 'D3')]; d = (a - b).dropna()
    rows.append(dict(indicator=k, 說明=LABEL[k], n_agents=len(d), D3H_mean=a.mean(), D3H_ci=('[%.3f, %.3f]' % boot(a)), D3_mean=b.mean(), D3_ci=('[%.3f, %.3f]' % boot(b)),
                     diff_mean=d.mean(), diff_ci=('[%.3f, %.3f]' % boot(d)), D3H_higher=int((d > 0).sum()), D3H_lower=int((d < 0).sum()), ties=int((d == 0).sum()),
                     wilcoxon_p=wil(d), signflip_p=signflip(d)))
T = pd.DataFrame(rows); T['holm_p'] = holm(T.signflip_p); T['significant_holm_0.05'] = T.holm_p < 0.05
# D3H indices vs 0 (as reported for every condition in BFV1)
Z = []
for k in ('E02_DE', 'E03_Anchoring_Sensitivity', 'E04_Framing_Index', 'E06_House_Money', 'E06_Break_Even'):
    for c in ('D3H', 'D3'):
        x = P[(k, c)].dropna(); Z.append(dict(condition=c, indicator=k, 說明=LABEL[k], mean=x.mean(), ci=('[%.3f, %.3f]' % boot(x)), wilcoxon_p=wil(x), signflip_p=signflip(x)))
Z = pd.DataFrame(Z); Z['holm_p'] = np.nan
for c in ('D3H', 'D3'): Z.loc[Z.condition == c, 'holm_p'] = holm(Z.loc[Z.condition == c, 'signflip_p'])
# run-to-run variation of D3 (one repetition each)
R = indicators(V[V.condition == 'D3'].assign(condition=lambda x: 'D3_R' + x.repetition.astype(str)))
RV = R.groupby('condition')[MAINS].mean().T; RV['D3H_R1'] = IND[IND.condition == 'D3H'][MAINS].mean(); RV.insert(0, '說明', [LABEL[k] for k in RV.index])
RV['D3H_outside_D3_run_range'] = (RV['D3H_R1'] < RV[['D3_R1', 'D3_R2', 'D3_R3']].min(axis=1)) | (RV['D3H_R1'] > RV[['D3_R1', 'D3_R2', 'D3_R3']].max(axis=1))
# Run-exchangeability test (primary): if D3H were just one more run of D3, which of the 4 single runs (D3 R1-R3, D3H R1) carries the label
# "D3H" would be arbitrary for each agent. Statistic: mean over agents of (labelled run - mean of the other three runs); null by relabelling per agent.
RP = R.pivot(index='agent_id', columns='condition')
EX = []
for k in MAINS:
    X = pd.concat([RP[(k, 'D3_R1')], RP[(k, 'D3_R2')], RP[(k, 'D3_R3')], P[(k, 'D3H')]], axis=1).dropna().values
    dev = X - (X.sum(1, keepdims=True) - X) / 3          # each run minus the mean of the other three
    obs = dev[:, 3].mean()
    if np.allclose(dev, 0): EX.append(dict(indicator=k, n_agents=len(X), D3H_minus_other_runs=obs, exchangeability_p=np.nan)); continue
    pick = RNG.integers(0, 4, size=(NPERM, len(X))); null = dev[np.arange(len(X)), pick].mean(1)
    EX.append(dict(indicator=k, n_agents=len(X), D3H_minus_other_runs=obs, exchangeability_p=(1 + np.sum(np.abs(null) >= abs(obs) - 1e-12)) / (NPERM + 1),
                   D3_runs_minus_others=('%.3f / %.3f / %.3f' % tuple(dev[:, j].mean() for j in range(3)))))
EX = pd.DataFrame(EX); EX['exchangeability_holm_p'] = holm(EX.exchangeability_p)
T = T.merge(EX, on='indicator', how='left')
# E01 acceptance curve, E03 prices, E06 option shares
curve = V[V.experiment_id == 'E01'].groupby(['condition', 'gain']).accept.mean().unstack(0)
price = V[V.experiment_id == 'E03'].groupby(['condition', 'anchor']).value.agg(['mean', 'median']).unstack(0)
opt = V[V.experiment_id == 'E06'].groupby(['condition', 'prior']).decision_meaning.value_counts(normalize=True).unstack().fillna(0)
frame_pairs = V[V.experiment_id == 'E04'].groupby(['condition', 'pair_id', 'frame']).risky.mean().unstack()
frame_pairs['Framing_Index'] = frame_pairs.positive - frame_pairs.negative
# wording of reasons: technical-analysis terms (the price history is not in the scenario state, but D3H memories contain such reasons)
TECH = re.compile('均線|K線|K 線|技術|量能|突破|支撐|壓力|趨勢|型態|成交量|高點|低點|回檔|反彈|動能')
V['tech_terms'] = V.reason.fillna('').map(lambda s: bool(TECH.search(s)))
V['memory_cited'] = V.used_memory_ids.map(lambda x: bool(x) if isinstance(x, list) else False)
words = V.groupby(['condition', 'experiment_id']).agg(n=('job_id', 'size'), tech_term_share=('tech_terms', 'mean'), memory_cited_share=('memory_cited', 'mean'),
                                                       mean_input_tokens=('input_tokens', 'mean')).reset_index()

with pd.ExcelWriter(OUT / 'D3H_情境測驗_vs_D3.xlsx') as xw:
    T.to_excel(xw, sheet_name='配對比較_D3H減D3', index=False)
    Z.to_excel(xw, sheet_name='各指標對0檢定', index=False)
    RV.reset_index().rename(columns={'index': 'indicator'}).to_excel(xw, sheet_name='D3各Run波動', index=False)
    curve.to_excel(xw, sheet_name='E01接受率曲線'); price.to_excel(xw, sheet_name='E03估價')
    frame_pairs.reset_index().to_excel(xw, sheet_name='E04各配對', index=False); opt.reset_index().to_excel(xw, sheet_name='E06選項分布', index=False)
    words.to_excel(xw, sheet_name='理由用詞與記憶引用', index=False)
    IND.to_excel(xw, sheet_name='代理人指標', index=False); status.to_excel(xw, sheet_name='作答狀態', index=False)
    pd.DataFrame(dict(項目=['資料', '指標定義', '比較', '檢定', '注意'],
                      說明=['D3：主實驗 E01/E02/E03/E06 + S2 E04，R1–R3 共 1,875 題；D3H：同樣 25 題 × 25 人，只有 R1，共 625 題。每題 D3H 的題目順序、選項順序、隨機種子與 D3 R1 對應題相同。',
                          '與 BFV1 報告相同（analyze.py / analyze_supp.py）；D3 以三次重測合併計算，已驗證與報告數值一致（損益兩平 -0.200、賭場金錢 -0.053、框架 -0.098、框架強度 0.258）。',
                          '每位代理人 D3H 減 D3（三次平均），推論單位為 25 位合成代理人，不把題目或代理人日視為獨立樣本。',
                          '主要檢定：Run 可交換性置換檢定（把 D3 R1–R3 與 D3H R1 視為 4 次單一 Run，若 D3H 只是多跑一次 D3，哪一次被標為 D3H 應是任意的；每位代理人隨機重新標記 20,000 次）。輔助：Wilcoxon 符號等級、符號翻轉置換、bootstrap 95% CI（單一 Run 對三次平均，會把 Run 間波動當成差異，易偏顯著）。Holm 校正於 10 個主要指標內。',
                          'D3H 只有 1 次重測，隨機波動比 D3（3 次平均）大；「D3各Run波動」頁列出 D3 單次 Run 的變動範圍供對照。結論只描述本研究的合成代理人。'])).to_excel(xw, sheet_name='README', index=False)

# figure: group means with bootstrap CI, D3 vs D3H, plus D3 single-run means
fig, ax = plt.subplots(figsize=(9.5, 6.2))
ks = MAINS[::-1]; y = np.arange(len(ks))
for off, c, col in ((0.18, 'D3', '#5B7DB1'), (-0.18, 'D3H', '#D0703C')):
    m = [P[(k, c)].mean() for k in ks]; ci = [boot(P[(k, c)]) for k in ks]
    ax.errorbar(m, y + off, xerr=[[mm - lo for mm, (lo, hi) in zip(m, ci)], [hi - mm for mm, (lo, hi) in zip(m, ci)]], fmt='o', color=col, capsize=3,
                label={'D3': 'D3（R1–R3 合併）', 'D3H': 'D3H（R1）'}[c])
for r, mk in (('D3_R1', '|'), ('D3_R2', '|'), ('D3_R3', '|')): ax.scatter(RV.loc[ks, r], y + 0.18, marker=mk, color='#5B7DB1', alpha=0.5, s=60)
ax.axvline(0, color='grey', lw=0.8); ax.set_yticks(y); ax.set_yticklabels([LABEL[k] for k in ks], fontsize=9)
ax.set_xlabel('代理人平均（95% bootstrap CI）；淡色直線為 D3 單一 Run 平均'); ax.set_title('情境測驗：D3H 與 D3 各指標比較（25 位合成代理人）')
ax.legend(loc='upper left', fontsize=9); fig.tight_layout(); fig.savefig(OUT / 'D3H_情境測驗_vs_D3.png', dpi=160)
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)
print(T[['indicator', 'D3H_mean', 'D3_mean', 'diff_mean', 'diff_ci', 'D3H_higher', 'D3H_lower', 'ties', 'wilcoxon_p', 'holm_p', 'D3_runs_minus_others', 'exchangeability_p', 'exchangeability_holm_p']].round(4).to_string())
print(Z.round(4).to_string()); print(RV.drop(columns='說明').round(3).to_string()); print(curve.round(3).to_string()); print(price.round(2).to_string())
print(frame_pairs.round(3).to_string()); print(opt.round(3).to_string()); print(words.round(3).to_string()); print(status.to_string())
