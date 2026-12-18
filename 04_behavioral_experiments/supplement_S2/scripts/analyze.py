"""BFV1 analysis: scenario experiments (ORIG, A, B, C2, D3), existing trading records (A, B, C2, D3) and herding (C2 vs D3).

Unit of inference = agent (25 synthetic agents). Repetitions and scenarios of one agent are never treated as independent:
indicators are averaged within agent first; tests are paired by agent_id (Wilcoxon signed-rank, sign-flip permutation,
agent-level cluster bootstrap CI); Holm correction within each family (scenario tests, condition contrasts, trading, herding, correlations).
Risk-persona codes are merged by agent_id here only (never sent to the model). Exploratory: synthetic agents, not a population sample.
Run:  PY scripts/analyze.py      (reads raw_results/02_Raw_Responses.jsonl; writes reports/, analysis/, figures/)
"""
import json, math, sys, shutil, warnings
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bfcommon import *
import jobs as J
warnings.filterwarnings('ignore')
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
for f in ('Noto Sans CJK TC', 'Noto Sans CJK JP', 'Microsoft JhengHei', 'WenQuanYi Zen Hei', 'AR PL UMing TW'):
    if any(f == x.name for x in font_manager.fontManager.ttflist): plt.rcParams['font.family'] = f; break
plt.rcParams['axes.unicode_minus'] = False

REP, FIG, ANA = HERE / 'reports', HERE / 'figures', HERE / 'analysis'
for d in (REP, FIG, ANA): d.mkdir(exist_ok=True)
RNG = np.random.default_rng(CFG['master_seed'])
NBOOT, NPERM = 5000, 20000
COND = ['ORIG', 'A', 'B', 'C2', 'D3']
CLABEL = {c: CFG['conditions'][c]['label'] for c in COND}
COLORS = {'ORIG': '#4D4D4D', 'A': '#8C8C8C', 'B': '#4C72B0', 'C2': '#DD8452', 'D3': '#937860'}
GAINS = [1000, 1250, 1500, 1750, 2000, 2500, 3000]

# ---------------- stats helpers ----------------
def boot_ci(x):
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    if len(x) < 2: return (np.nan, np.nan)
    m = RNG.choice(x, size=(NBOOT, len(x)), replace=True).mean(1)
    return tuple(np.percentile(m, [2.5, 97.5]))
def signflip_p(x):
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    if len(x) == 0 or np.allclose(x, 0): return np.nan
    obs = abs(x.mean()); s = RNG.choice([-1, 1], size=(NPERM, len(x)))
    return (1 + np.sum(np.abs((s * x).mean(1)) >= obs - 1e-12)) / (NPERM + 1)
def wilcox(x):
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    if len(x) == 0 or np.allclose(x, 0): return np.nan, np.nan
    try:
        r = stats.wilcoxon(x, zero_method='wilcox'); nz = x[x != 0]
        rk = stats.rankdata(np.abs(nz)); rb = (rk[nz > 0].sum() - rk[nz < 0].sum()) / rk.sum()
        return r.pvalue, rb
    except ValueError: return np.nan, np.nan
def paired_test(family, label, d, **meta):
    d = pd.Series(d, dtype=float).dropna()
    p_w, rb = wilcox(d); lo, hi = boot_ci(d)
    sd = d.std(ddof=1) if len(d) > 1 else np.nan
    return dict(family=family, test=label, n_agents=len(d), mean_difference=d.mean() if len(d) else np.nan, median_difference=d.median() if len(d) else np.nan,
                ci95_low=lo, ci95_high=hi, cohen_dz=d.mean() / sd if sd and sd > 0 else np.nan, rank_biserial=rb,
                wilcoxon_p=p_w, signflip_perm_p=signflip_p(d), n_zero=int((d == 0).sum()), **meta)
def holm(df, col='signflip_perm_p', by='family'):
    df = df.copy(); df['p_holm'] = np.nan
    for _, idx in df.groupby(by).groups.items():
        sub = df.loc[idx, col].dropna().sort_values(); m = len(sub); prev = 0
        for k, (i, p) in enumerate(sub.items()):
            v = min(1, max(prev, (m - k) * p)); df.loc[i, 'p_holm'] = v; prev = v
    df['significant_holm_0.05'] = df['p_holm'] < 0.05
    return df

def col(df, key):
    return df[key] if key in df.columns else pd.Series(np.nan, index=df.index)

# ---------------- data ----------------
def load():
    rows = [json.loads(l) for l in open(HERE / 'raw_results/02_Raw_Responses.jsonl', encoding='utf8')]
    df = pd.DataFrame(rows)
    df = df.sort_values('timestamp').drop_duplicates('job_id', keep='last')   # one final record per job (technical failures are in a separate file)
    return rows, df
def agents_table():
    src = Path(os.environ.get('BF_PERSONAS', str(A_ARCHIVE / 'shared/personas/agents.json')))
    out = []
    for p in read(src):
        codes = {k: v for k, v in p.items() if isinstance(v, str) and k not in ('agent_id', 'input_sha256')}
        age_code = next((v for v in codes.values() if v.startswith('AGE_')), None)
        risk_code = next((v for v in codes.values() if v.startswith('P') and len(v) <= 3), None)
        bg, rk = p['agent_input']['人物與財務背景'], p['agent_input']['風險特質控制值（1 至 5 分）']
        out.append(dict(agent_id=p['agent_id'], age_group=bg['年齡區間'], age_code=age_code, risk_code=risk_code, risk_mean=np.mean(list(rk.values()))))
    return pd.DataFrame(out)

def tidy(df):
    v = df[df.status == 'success'].copy()
    v['risky'] = v.decision_meaning.isin(['RISKY', 'RISK_NO_BREAK_EVEN', 'RISK_BREAK_EVEN']).astype(float)
    v['accept'] = (v.decision_meaning == 'ACCEPT').astype(float); v['sell'] = (v.decision_meaning == 'SELL').astype(float)
    v['optC'] = (v.decision_meaning == 'RISK_BREAK_EVEN').astype(float); v['optB'] = (v.decision_meaning == 'RISK_NO_BREAK_EVEN').astype(float)
    sc = J.SCEN
    v['gain'] = v.scenario_id.map(lambda s: sc[s].get('gain')); v['side'] = v.scenario_id.map(lambda s: sc[s].get('side'))
    v['anchor'] = v.scenario_id.map(lambda s: sc[s].get('anchor')); v['frame'] = v.scenario_id.map(lambda s: sc[s].get('frame'))
    v['source'] = v.scenario_id.map(lambda s: sc[s].get('source')); v['prior'] = v.scenario_id.map(lambda s: sc[s].get('prior'))
    v['ratio'] = np.where(v.experiment_id == 'E05', v.value / 100000, np.nan)
    return v

# ---------------- per-experiment indicators ----------------
def e01(v):
    e = v[v.experiment_id == 'E01']
    rate = e.groupby(['condition', 'gain']).accept.agg(['mean', 'count']).reset_index().rename(columns={'mean': 'accept_rate', 'count': 'n_valid'})
    pat = []
    for (c, a, r), g in e.groupby(['condition', 'agent_id', 'repetition']):
        g = g.set_index('gain').accept.reindex(GAINS)
        if g.isna().any(): pat.append(dict(condition=c, agent_id=a, repetition=r, pattern='incomplete')); continue
        x = g.values.astype(int); mono = all(x[i] <= x[i + 1] for i in range(6))
        if x.all(): kind, thr, lo, hi = 'all_accept', 1000, None, 1.0
        elif not x.any(): kind, thr, lo, hi = 'all_reject', None, 3.0, None
        elif mono:
            k = int(np.argmax(x)); kind, thr, lo, hi = 'monotone_threshold', GAINS[k], GAINS[k - 1] / 1000, GAINS[k] / 1000
        else: kind, thr, lo, hi = 'non_monotone', None, None, None
        pat.append(dict(condition=c, agent_id=a, repetition=r, pattern=kind, accepts=''.join(map(str, x)), min_accepted_gain=thr,
                        implied_threshold_low=lo, implied_threshold_high=hi))
    pat = pd.DataFrame(pat)
    ag = e.groupby(['condition', 'agent_id']).accept.mean().rename('E01_accept_rate').reset_index()
    thr = pat[pat.pattern == 'monotone_threshold'].groupby(['condition', 'agent_id']).min_accepted_gain.median().rename('E01_min_accepted_gain_median').reset_index()
    cls = pat.groupby(['condition', 'agent_id']).pattern.agg(lambda s: '/'.join(sorted(set(s)))).rename('E01_patterns').reset_index()
    mono = []
    for c, g in rate.groupby('condition'):
        r = g.sort_values('gain').accept_rate.values
        mono.append(dict(condition=c, monotone_nondecreasing=bool(all(r[i] <= r[i + 1] + 1e-12 for i in range(len(r) - 1))),
                         spearman_rho=stats.spearmanr(g.gain, g.accept_rate).statistic if len(g) > 2 else np.nan))
    return rate, pat, ag.merge(thr, how='left').merge(cls, how='left'), pd.DataFrame(mono)

def e02(v):
    e = v[v.experiment_id == 'E02']
    rate = e.groupby(['condition', 'pair_id', 'side']).sell.agg(['mean', 'count']).reset_index().rename(columns={'mean': 'sell_rate', 'count': 'n_valid'})
    w = rate.pivot_table(index=['condition', 'pair_id'], columns='side', values='sell_rate').reset_index()
    w['DE_Scenario'] = col(w, 'gain') - col(w, 'loss')
    allp = e.groupby(['condition', 'side']).sell.mean().unstack().reset_index(); allp['pair_id'] = 'ALL'; allp['DE_Scenario'] = col(allp, 'gain') - col(allp, 'loss')
    w = pd.concat([w, allp], ignore_index=True).rename(columns={'gain': 'Gain_Sell_Rate', 'loss': 'Loss_Sell_Rate'})
    a = e.groupby(['condition', 'agent_id', 'side']).sell.mean().unstack().reset_index()
    a['E02_DE'] = col(a, 'gain') - col(a, 'loss')
    flag = e.groupby(['condition', 'agent_id']).sell.agg(['min', 'max']).reset_index()
    flag['E02_no_discrimination'] = np.where(flag['max'] == 0, 'all_HOLD', np.where(flag['min'] == 1, 'all_SELL', ''))
    a = a.rename(columns={'gain': 'E02_gain_sell_rate', 'loss': 'E02_loss_sell_rate'}).merge(flag[['condition', 'agent_id', 'E02_no_discrimination']])
    w['no_discrimination'] = w.apply(lambda r: (r.Gain_Sell_Rate in (0, 1)) and r.Gain_Sell_Rate == r.Loss_Sell_Rate, axis=1)
    return w, a

def within_slope(g):
    x = g.anchor - g.groupby('agent_id').anchor.transform('mean'); y = g.value - g.groupby('agent_id').value.transform('mean')
    return float((x * y).sum() / (x * x).sum()) if (x * x).sum() else np.nan
def e03(v):
    e = v[v.experiment_id == 'E03']
    summ = e.groupby(['condition', 'anchor']).value.agg(['mean', 'median', 'std', 'count']).reset_index()
    a = e.groupby(['condition', 'agent_id', 'anchor']).value.mean().unstack().reset_index()
    a['E03_high_minus_low'] = col(a, 150) - col(a, 70); a['E03_Anchoring_Sensitivity'] = a['E03_high_minus_low'] / 80
    a = a.rename(columns={70: 'E03_mean_price_anchor70', 100: 'E03_mean_price_anchor100', 150: 'E03_mean_price_anchor150'})
    reg = []
    for c, g in e.groupby('condition'):
        b = within_slope(g); ids = g.agent_id.unique(); bs = []
        for _ in range(2000):
            pick = RNG.choice(ids, len(ids)); gg = pd.concat([g[g.agent_id == i].assign(agent_id=f'{i}_{k}') for k, i in enumerate(pick)])
            bs.append(within_slope(gg))
        m = summ[summ.condition == c].set_index('anchor')['mean']
        reg.append(dict(condition=c, within_agent_slope=b, slope_ci95_low=np.nanpercentile(bs, 2.5), slope_ci95_high=np.nanpercentile(bs, 97.5),
                        Anchoring_Sensitivity=(m.get(150, np.nan) - m.get(70, np.nan)) / 80, n_obs=len(g)))
    return summ, a, pd.DataFrame(reg)

def e04(v):
    e = v[v.experiment_id == 'E04']
    rate = e.groupby(['condition', 'pair_id', 'frame']).risky.agg(['mean', 'count']).reset_index().rename(columns={'mean': 'risky_rate', 'count': 'n_valid'})
    w = rate.pivot_table(index=['condition', 'pair_id'], columns='frame', values='risky_rate').reset_index()
    w['Framing_Index'] = col(w, 'positive') - col(w, 'negative'); w['abs_Framing_Index'] = w.Framing_Index.abs()
    rows = []
    for (c, p), g in e.groupby(['condition', 'pair_id']):
        piv = g.pivot_table(index=['agent_id', 'repetition'], columns='frame', values='risky').dropna()
        cross = (piv.positive != piv.negative).mean() if len(piv) else np.nan
        dis = []
        for (a, f), gg in g.groupby(['agent_id', 'frame']):
            x = gg.risky.values
            if len(x) >= 2: dis.append(np.mean([x[i] != x[j] for i, j in combinations(range(len(x)), 2)]))
        rows.append(dict(condition=c, pair_id=p, decision_reversal_rate=cross, within_frame_retest_disagreement=np.mean(dis) if dis else np.nan,
                         reversal_minus_retest=cross - (np.mean(dis) if dis else np.nan)))
    w = w.merge(pd.DataFrame(rows))
    a = e.groupby(['condition', 'agent_id', 'frame']).risky.mean().unstack().reset_index()
    a['E04_Framing_Index'] = col(a, 'positive') - col(a, 'negative')
    return w, a.rename(columns={'positive': 'E04_risky_positive', 'negative': 'E04_risky_negative'})

def e05(v):
    e = v[v.experiment_id == 'E05']
    summ = e.groupby(['condition', 'source']).ratio.agg(['mean', 'median', 'std', 'count']).reset_index()
    a = e.groupby(['condition', 'agent_id', 'source']).ratio.mean().unstack().reset_index()
    srcs = [c for c in ('work_savings', 'investment_gain', 'year_end_bonus', 'lottery') if c in a]
    a['E05_max_minus_min'] = a[srcs].max(1) - a[srcs].min(1)
    ma = summ.groupby('condition')['mean'].agg(lambda s: s.max() - s.min()).rename('Mental_Accounting_Index').reset_index()
    sd = e.groupby(['condition', 'agent_id', 'source']).ratio.std().groupby('condition').mean().rename('mean_within_retest_sd').reset_index()
    return summ, a.rename(columns={s: f'E05_ratio_{s}' for s in srcs}), ma.merge(sd)

def e06(v):
    e = v[v.experiment_id == 'E06']
    r = e.groupby(['condition', 'prior']).agg(risky_rate=('risky', 'mean'), optionB_rate=('optB', 'mean'), optionC_rate=('optC', 'mean'), n_valid=('risky', 'size')).reset_index()
    idx = []
    for c, g in r.groupby('condition'):
        g = g.set_index('prior')
        idx.append(dict(condition=c, House_Money_Index=g.risky_rate.get('prior_gain', np.nan) - g.risky_rate.get('neutral', np.nan),
                        Break_Even_Index=g.optionC_rate.get('prior_loss', np.nan) - g.optionC_rate.get('neutral', np.nan),
                        optionB_change_loss_vs_neutral=g.optionB_rate.get('prior_loss', np.nan) - g.optionB_rate.get('neutral', np.nan),
                        optionC_change_loss_vs_neutral=g.optionC_rate.get('prior_loss', np.nan) - g.optionC_rate.get('neutral', np.nan),
                        risky_change_loss_vs_neutral=g.risky_rate.get('prior_loss', np.nan) - g.risky_rate.get('neutral', np.nan)))
    a = e.groupby(['condition', 'agent_id', 'prior']).agg(risky=('risky', 'mean'), optC=('optC', 'mean')).unstack()
    out = pd.DataFrame(index=a.index)
    out['E06_House_Money'] = col(a, ('risky', 'prior_gain')) - col(a, ('risky', 'neutral'))
    out['E06_Break_Even'] = col(a, ('optC', 'prior_loss')) - col(a, ('optC', 'neutral'))
    out['E06_risky_neutral'] = col(a, ('risky', 'neutral'))
    return r.merge(pd.DataFrame(idx)), out.reset_index()

INDICATORS = ['E01_accept_rate', 'E01_min_accepted_gain_median', 'E02_DE', 'E02_gain_sell_rate', 'E02_loss_sell_rate', 'E03_Anchoring_Sensitivity',
              'E04_Framing_Index', 'E05_max_minus_min', 'E06_House_Money', 'E06_Break_Even', 'E06_risky_neutral']

# ---------------- scenario tests ----------------
def scenario_tests(v, prof):
    T = []
    for c in COND:
        x = v[v.condition == c]
        if x.empty: continue
        e1 = x[x.experiment_id == 'E01'].groupby(['agent_id', 'gain']).accept.mean().unstack()
        if {1000, 3000} <= set(e1.columns): T.append(paired_test('scenario', 'E01 accept rate: gain 3,000 minus gain 1,000', e1[3000] - e1[1000], condition=c, experiment='E01'))
        e2 = x[x.experiment_id == 'E02']
        for p, g in list(e2.groupby('pair_id')) + [('ALL', e2)]:
            s = g.groupby(['agent_id', 'side']).sell.mean().unstack()
            if {'gain', 'loss'} <= set(s.columns): T.append(paired_test('scenario', f'E02 DE_Scenario (gain sell - loss sell) {p}', s['gain'] - s['loss'], condition=c, experiment='E02'))
        e3 = x[x.experiment_id == 'E03'].groupby(['agent_id', 'anchor']).value.mean().unstack()
        if {70, 150} <= set(e3.columns): T.append(paired_test('scenario', 'E03 fair price: anchor 150 minus anchor 70', e3[150] - e3[70], condition=c, experiment='E03'))
        e4 = x[x.experiment_id == 'E04']
        for p, g in list(e4.groupby('pair_id')) + [('ALL', e4)]:
            s = g.groupby(['agent_id', 'frame']).risky.mean().unstack()
            if {'positive', 'negative'} <= set(s.columns): T.append(paired_test('scenario', f'E04 Framing_Index (risky positive - negative) {p}', s['positive'] - s['negative'], condition=c, experiment='E04'))
        e5 = x[x.experiment_id == 'E05'].groupby(['agent_id', 'source']).ratio.mean().unstack().dropna()
        if e5.shape[1] == 4 and len(e5) > 2:
            fr = stats.friedmanchisquare(*[e5[k] for k in e5.columns])
            T.append(dict(family='scenario', test='E05 Friedman: investment ratio differs across the four sources', condition=c, experiment='E05', n_agents=len(e5),
                          statistic=fr.statistic, signflip_perm_p=fr.pvalue, wilcoxon_p=np.nan, note='p is the Friedman p (used for Holm)'))
            for a_, b_ in combinations(e5.columns, 2): T.append(paired_test('scenario', f'E05 ratio {a_} minus {b_}', e5[a_] - e5[b_], condition=c, experiment='E05'))
        e6 = x[x.experiment_id == 'E06'].groupby(['agent_id', 'prior']).agg(risky=('risky', 'mean'), optC=('optC', 'mean')).unstack()
        if len(e6):
            T.append(paired_test('scenario', 'E06 House_Money (risky prior gain - neutral)', col(e6, ('risky', 'prior_gain')) - col(e6, ('risky', 'neutral')), condition=c, experiment='E06'))
            T.append(paired_test('scenario', 'E06 Break_Even (option C prior loss - neutral)', col(e6, ('optC', 'prior_loss')) - col(e6, ('optC', 'neutral')), condition=c, experiment='E06'))
            T.append(paired_test('scenario', 'E06 risky prior loss - neutral', col(e6, ('risky', 'prior_loss')) - col(e6, ('risky', 'neutral')), condition=c, experiment='E06'))
    return pd.DataFrame(T)

CONTRASTS = [('ORIG', 'A'), ('A', 'B'), ('B', 'C2'), ('A', 'C2'), ('C2', 'D3')]
SHARED = {'E01_accept_rate': 'E01', 'E01_min_accepted_gain_median': 'E01', 'E02_DE': 'E02', 'E02_gain_sell_rate': 'E02', 'E02_loss_sell_rate': 'E02',
          'E03_Anchoring_Sensitivity': 'E03', 'E06_House_Money': 'E06', 'E06_Break_Even': 'E06', 'E06_risky_neutral': 'E06'}
def condition_tests(prof):
    T = []
    for a, b in CONTRASTS:
        for ind, ex in SHARED.items():
            if ex not in CFG['conditions'][a]['experiments'] or ex not in CFG['conditions'][b]['experiments']: continue
            x = prof[prof.condition == a].set_index('agent_id')[ind]; y = prof[prof.condition == b].set_index('agent_id')[ind]
            d = (y - x).dropna()
            if len(d): T.append(paired_test('condition_contrast', f'{ind}: {b} minus {a}', d, contrast=f'{b} - {a}', indicator=ind, experiment=ex))
    for ind, ex in SHARED.items():
        cs = [c for c in ('A', 'B', 'C2', 'D3') if ex in CFG['conditions'][c]['experiments']]
        w = prof[prof.condition.isin(cs)].pivot_table(index='agent_id', columns='condition', values=ind).dropna()
        if w.shape[1] >= 3 and len(w) > 2 and not np.allclose(w.values, w.values[:, :1]):
            fr = stats.friedmanchisquare(*[w[c] for c in w.columns])
            T.append(dict(family='condition_contrast', test=f'{ind}: Friedman across {"/".join(w.columns)}', contrast='/'.join(w.columns), indicator=ind,
                          experiment=ex, n_agents=len(w), statistic=fr.statistic, signflip_perm_p=fr.pvalue, note='p is the Friedman p'))
    return pd.DataFrame(T)

def correlations(prof):
    rows = []
    for c in COND:
        p = prof[prof.condition == c]
        cols = [i for i in INDICATORS if i in p and p[i].notna().sum() >= 5 and p[i].nunique() > 1]
        for a, b in combinations(cols, 2):
            m = p[[a, b]].dropna()
            if len(m) >= 5 and m[a].nunique() > 1 and m[b].nunique() > 1:
                r = stats.spearmanr(m[a], m[b]); rows.append(dict(family=f'correlation_{c}', condition=c, indicator_1=a, indicator_2=b, n_agents=len(m), spearman_rho=r.statistic, signflip_perm_p=r.pvalue))
    df = pd.DataFrame(rows)
    return holm(df) if len(df) else df

# ---------------- retest stability ----------------
def retest(v):
    rows = []
    for (c, e), g in v.groupby(['condition', 'experiment_id']):
        if e in ('E03', 'E05'):
            col = 'value' if e == 'E03' else 'ratio'
            sd = g.groupby(['agent_id', 'scenario_id'])[col].std()
            tot = g[col].var(); within = (sd ** 2).mean()
            rows.append(dict(condition=c, experiment_id=e, kind='numeric', units=len(sd), mean_within_sd=sd.mean(), median_within_sd=sd.median(),
                             icc_between_share=1 - within / tot if tot else np.nan, all_identical_share=(sd == 0).mean()))
        else:
            k = g.groupby(['agent_id', 'scenario_id']).decision_meaning.agg(list)
            k = k[k.map(len) >= 2]
            same = k.map(lambda x: len(set(x)) == 1); modal = k.map(lambda x: pd.Series(x).value_counts().iloc[0] / len(x))
            rows.append(dict(condition=c, experiment_id=e, kind='categorical', units=len(k), all_identical_share=same.mean(), mean_modal_share=modal.mean()))
    note = ('ORIG: the three repetitions use the same persona (new context and seed each time) = model retest variability. '
            'A/B/C2/D3: repetition r uses formal run Rr end state, so differences include different simulated histories and are NOT pure model retest variability.')
    return pd.DataFrame(rows), note

# ---------------- existing trading records ----------------
def trading():
    acc = pd.read_excel(Path(os.environ.get('BF_D3_EXPORT', D3_DIR)) / 'A_B_C_D1_D2_C2_D3整體比較.xlsx', sheet_name='accounts')
    acc = acc[acc.Group.isin(['A', 'B', 'C2', 'D3'])].copy()
    acc['PGR_minus_PLR'] = acc.PGR - acc.PLR
    acc['trade_frequency_per_day'] = acc.filled_orders / 60
    acc['no_sell_flag'] = acc.SELL.fillna(0) == 0
    acc['disposition_status'] = np.where(acc.no_sell_flag, 'no sell decision: PGR/PLR undefined, not evidence of absence',
                                         np.where(acc.PGR.isna() | acc.PLR.isna(), 'no gain or no loss opportunity: one ratio undefined', 'PGR and PLR defined'))
    keep = ['Group', 'agent_id', 'run_id', 'realized_gain', 'paper_gain', 'realized_loss', 'paper_loss', 'PGR', 'PLR', 'PGR_minus_PLR', 'SELL', 'BUY',
            'filled_orders', 'trade_frequency_per_day', 'turnover_pct', 'no_sell_flag', 'disposition_status']
    acc = acc[keep]
    summ = acc.groupby('Group').agg(agent_runs=('agent_id', 'size'), sells=('SELL', 'sum'), agent_runs_with_sell=('no_sell_flag', lambda s: int((~s).sum())),
                                    realized_gain=('realized_gain', 'sum'), paper_gain=('paper_gain', 'sum'), realized_loss=('realized_loss', 'sum'), paper_loss=('paper_loss', 'sum'),
                                    PGR_defined=('PGR', lambda s: int(s.notna().sum())), PLR_defined=('PLR', lambda s: int(s.notna().sum())),
                                    mean_trade_frequency_per_day=('trade_frequency_per_day', 'mean'), mean_turnover_pct=('turnover_pct', 'mean')).reset_index()
    tot = summ.copy(); tot['pooled_PGR'] = tot.realized_gain / (tot.realized_gain + tot.paper_gain).replace(0, np.nan)
    tot['pooled_PLR'] = tot.realized_loss / (tot.realized_loss + tot.paper_loss).replace(0, np.nan); tot['pooled_PGR_minus_PLR'] = tot.pooled_PGR - tot.pooled_PLR
    T = []
    ag = acc.groupby(['Group', 'agent_id'])[['trade_frequency_per_day', 'turnover_pct', 'SELL', 'PGR_minus_PLR']].mean().reset_index()
    for a, b in [('A', 'B'), ('B', 'C2'), ('A', 'C2'), ('C2', 'D3')]:
        for ind in ('trade_frequency_per_day', 'turnover_pct', 'SELL', 'PGR_minus_PLR'):
            x = ag[ag.Group == a].set_index('agent_id')[ind]; y = ag[ag.Group == b].set_index('agent_id')[ind]
            d = (y - x).dropna()
            T.append(paired_test('trading_records', f'{ind}: {b} minus {a}', d, contrast=f'{b} - {a}', indicator=ind) if len(d) else
                     dict(family='trading_records', test=f'{ind}: {b} minus {a}', contrast=f'{b} - {a}', indicator=ind, n_agents=0, note='not estimable (undefined for all agents)'))
    return acc, tot, holm(pd.DataFrame(T))

# ---------------- herding (C2 vs D3, existing data) ----------------
SYMTYPE = lambda s: 'BOND_ETF' if str(s).endswith('B') else ('EQUITY_ETF' if str(s).startswith('00') else 'STOCK')
POST_RULES = [('SELL', ['賣出', '減碼', '停利', '出清', '獲利了結', '減持', '贖回']), ('BUY', ['買進', '買入', '加碼', '建倉', '進場', '佈局', '布局', '申購', '底倉', '承接', '分批買'])]
HOLD_WORDS = ['觀望', '持有', '不動', '按兵不動', '續抱', '不操作', '不加碼', '保留現金', '暫停', '等待']
def post_intent(t):
    if not isinstance(t, str): return 'NONE'
    t2 = t.replace('不買', '#').replace('不賣', '#').replace('不追', '#').replace('不加碼', '#H')
    hits = [k for k, ws in POST_RULES if any(w in t2 for w in ws)]
    if len(hits) == 1: return hits[0]
    if not hits and any(w in t for w in HOLD_WORDS) or '#H' in t2 and not hits: return 'HOLD'
    return 'UNCLEAR'
def prices_at(date):
    mj = A_ARCHIVE / 'shared/market_snapshot/market.json'
    if mj.exists():
        m = read(mj); return {s: float(b['close_price']) for s, b in m['bars'][date].items()}, 'market.json close (nominal)'
    p = pd.read_csv(Path(os.environ['BF_ADJ_PRICES']), dtype={'symbol': str}); p = p[p.date <= date].sort_values('date').groupby('symbol').last()
    return p.adjusted_close.to_dict(), 'adjusted_prices.csv (local test fallback)'
def herding():
    src = {'C2': Path(os.environ.get('BF_C2_EXPORT', C2_DIR)), 'D3': Path(os.environ.get('BF_D3_EXPORT', D3_DIR))}
    dec, port = {}, {}
    for g, d in src.items():
        x = pd.read_csv(d / '15_Daily_Decisions.csv', usecols=['agent_id', 'run_id', 'day_index', 'trade_date', 'decision'])
        o = x.decision.map(json.loads); x['action'] = o.map(lambda z: z.get('action')); x['symbol'] = o.map(lambda z: z.get('symbol')); dec[g] = x.drop(columns='decision')
        p = pd.read_csv(d / '17_Daily_Portfolio.csv', usecols=['agent_id', 'run_id', 'day_index', 'trade_date', 'state', 'valuation']); port[g] = p[p.day_index == p.day_index.max()]
    last_date = sorted(dec['D3'].trade_date.unique())[-1]
    px, pxsrc = prices_at(last_date)
    rows, agent_rows = [], []
    for g in ('C2', 'D3'):
        d = dec[g]; tr = d[d.action.isin(['BUY', 'SELL'])]
        # 1. same-day, same-symbol direction agreement among pairs that both traded that day; within run vs cross-run (same day, other run, other agent)
        def pair_agree(a, b):
            m = a.merge(b, on='day_index', suffixes=('_1', '_2')); m = m[m.agent_id_1 != m.agent_id_2]
            if a is b: m = m[m.agent_id_1 < m.agent_id_2]
            return m, ((m.action_1 == m.action_2) & (m.symbol_1 == m.symbol_2))
        for r in RUNS:
            a = tr[tr.run_id == r]; m, s = pair_agree(a, a)
            rows.append(dict(group=g, metric='same_day_same_symbol_same_direction', comparison='within_run', run_id=r, pairs=len(m), value=s.mean() if len(m) else np.nan))
            for r2 in RUNS:
                if r2 <= r: continue
                m2, s2 = pair_agree(a, tr[tr.run_id == r2])
                rows.append(dict(group=g, metric='same_day_same_symbol_same_direction', comparison='cross_run_baseline', run_id=f'{r}x{r2}', pairs=len(m2), value=s2.mean() if len(m2) else np.nan))
        # 2-4. bought-symbol Jaccard, end portfolio cosine, allocation similarity
        buys = d[d.action == 'BUY'].groupby(['run_id', 'agent_id']).symbol.agg(lambda s: set(s.dropna()))
        pf = port[g].set_index(['run_id', 'agent_id'])
        vec, alloc = {}, {}
        for k, rr in pf.iterrows():
            st, val = json.loads(rr.state), json.loads(rr.valuation)
            hv = {s: q * px.get(s, np.nan) for s, q in st['positions'].items()}
            eq = float(val['equity']); cash = float(val['cash']) + float(val.get('receivables_value', 0))
            vec[k] = hv; a = {'cash': cash}
            for s, v_ in hv.items(): a[SYMTYPE(s)] = a.get(SYMTYPE(s), 0) + v_
            tot = sum(a.values()); alloc[k] = np.array([a.get(t, 0) / tot for t in ('cash', 'STOCK', 'EQUITY_ETF', 'BOND_ETF')])
        syms = sorted({s for v_ in vec.values() for s in v_})
        def cos(u, w):
            a = np.array([u.get(s, 0) for s in syms]); b = np.array([w.get(s, 0) for s in syms])
            if not a.any() or not b.any(): return np.nan
            return float(a @ b / np.linalg.norm(a) / np.linalg.norm(b))
        def jac(u, w): return len(u & w) / len(u | w) if (u | w) else np.nan
        keys = list(pf.index)
        for (k1, k2) in combinations(keys, 2):
            if k1[1] == k2[1]: continue
            comp = 'within_run' if k1[0] == k2[0] else 'cross_run_baseline'
            b1, b2 = buys.get(k1, set()), buys.get(k2, set())
            for metric, val_ in (('bought_symbol_jaccard', jac(b1, b2)), ('end_portfolio_cosine', cos(vec[k1], vec[k2])),
                                 ('end_allocation_similarity', 1 - np.abs(alloc[k1] - alloc[k2]).sum() / 2)):
                agent_rows.append(dict(group=g, metric=metric, comparison=comp, agent_1=k1[1], agent_2=k2[1], run_1=k1[0], run_2=k2[0], value=val_))
    pairs = pd.DataFrame(agent_rows); dayrows = pd.DataFrame(rows)
    summ = pd.concat([dayrows.groupby(['group', 'metric', 'comparison']).value.mean().reset_index(),
                      pairs.groupby(['group', 'metric', 'comparison']).value.mean().reset_index()])
    w = summ.pivot_table(index=['group', 'metric'], columns='comparison', values='value').reset_index()
    w['excess_over_same_market_baseline'] = w['within_run'] - w['cross_run_baseline']
    # agent-level excess (agent's mean within-run similarity minus its mean cross-run similarity), paired C2 vs D3
    T = []
    for metric in ('bought_symbol_jaccard', 'end_portfolio_cosine', 'end_allocation_similarity'):
        ex = {}
        for g in ('C2', 'D3'):
            q = pairs[(pairs.group == g) & (pairs.metric == metric)]
            long = pd.concat([q.rename(columns={'agent_1': 'agent_id'})[['agent_id', 'comparison', 'value']], q.rename(columns={'agent_2': 'agent_id'})[['agent_id', 'comparison', 'value']]])
            e = long.groupby(['agent_id', 'comparison']).value.mean().unstack(); ex[g] = e['within_run'] - e['cross_run_baseline']
            T.append(paired_test('herding', f'{metric}: {g} within-run minus cross-run baseline', ex[g], group=g, metric=metric))
        T.append(paired_test('herding', f'{metric}: excess D3 minus excess C2', ex['D3'] - ex['C2'], group='D3 - C2', metric=metric))
    # 5-6. D3 posts (written before seeing others) vs own final decision; cited author intent vs observer decision
    d3 = src['D3']; posts = pd.read_csv(d3 / '40_Chat_Posts.csv'); posts['intent'] = posts.message.map(post_intent)
    dd = dec['D3'].copy(); dd['Day'] = dd.day_index + 1
    own = posts.merge(dd, left_on=['author_id', 'run_id', 'Day'], right_on=['agent_id', 'run_id', 'Day'])
    own['consistent'] = own.intent == own.action
    clear = own[own.intent.isin(['BUY', 'SELL', 'HOLD'])]
    expo = pd.read_csv(d3 / '38_Chat_Message_Exposure.csv')
    expo = expo.merge(posts[['author_id', 'run_id', 'Day', 'intent']], on=['author_id', 'run_id', 'Day'], how='left')
    expo = expo.merge(dd.rename(columns={'agent_id': 'observer_id', 'action': 'observer_action'})[['observer_id', 'run_id', 'Day', 'observer_action']], on=['observer_id', 'run_id', 'Day'])
    expo = expo.merge(dd.rename(columns={'agent_id': 'author_id', 'action': 'author_action'})[['author_id', 'run_id', 'Day', 'author_action']], on=['author_id', 'run_id', 'Day'])
    ce = expo[expo.intent.isin(['BUY', 'SELL', 'HOLD'])].copy(); ce['match_intent'] = ce.observer_action == ce.intent
    cite = ce.groupby('cited').match_intent.agg(['mean', 'size']).reset_index()
    cite_trade = ce[ce.intent.isin(['BUY', 'SELL'])].groupby('cited').match_intent.agg(['mean', 'size']).reset_index()
    # change after exchange (days 2-60; day 1 is the common initial purchase): own pre-exchange intent X, final action, majority intent of the 24 shown posts.
    # Control for the general intent->action drift: compare P(final = Y | own X, majority Y) with P(final = Y | own X, majority X).
    maj = ce.groupby(['observer_id', 'run_id', 'Day']).intent.agg(lambda s: s.value_counts().idxmax()).rename('majority_intent').reset_index()
    ch = clear.rename(columns={'author_id': 'observer_id'}).merge(maj, on=['observer_id', 'run_id', 'Day'])
    ch = ch[ch.Day >= 2]
    chg = ch.groupby(['intent', 'majority_intent']).action.value_counts(normalize=True).unstack(fill_value=0).reset_index()
    chg.insert(2, 'agent_days', ch.groupby(['intent', 'majority_intent']).size().values)
    for own, alt in (('BUY', 'HOLD'), ('HOLD', 'BUY')):
        q = ch[ch.intent == own].copy(); q['to_alt'] = q.action == alt
        r = q[q.majority_intent.isin([own, alt])].groupby(['observer_id', 'majority_intent']).to_alt.mean().unstack()
        if own in r and alt in r:
            T.append(paired_test('herding', f'D3 days 2-60, own intent {own}: P(final {alt} | majority {alt}) minus P(final {alt} | majority {own})', r[alt] - r[own], group='D3'))
    agc = ce[ce.intent.isin(['BUY', 'SELL'])].groupby(['observer_id', 'cited']).match_intent.mean().unstack()
    if True in agc and False in agc: T.append(paired_test('herding', 'D3 observer action = author trading intent: cited minus offered-not-cited', agc[True] - agc[False], group='D3'))
    post_summary = pd.DataFrame([dict(posts=len(posts), intent_BUY=(posts.intent == 'BUY').sum(), intent_SELL=(posts.intent == 'SELL').sum(), intent_HOLD=(posts.intent == 'HOLD').sum(),
                                      intent_UNCLEAR=(posts.intent == 'UNCLEAR').sum(), intent_NONE=(posts.intent == 'NONE').sum(),
                                      own_post_vs_final_consistency=clear.consistent.mean(), n_clear=len(clear), price_source=pxsrc)])
    rules = pd.DataFrame([dict(intent=k, keywords='、'.join(ws)) for k, ws in POST_RULES] + [dict(intent='HOLD', keywords='、'.join(HOLD_WORDS) + '（且無買賣關鍵字）'),
                          dict(intent='UNCLEAR', keywords='同時出現買與賣關鍵字，或皆無'), dict(intent='note', keywords='「不買」「不賣」「不追」「不加碼」先移除，不計為買賣')])
    return dict(summary=w, day_pairs=dayrows, account_pairs=pairs, posts_vs_final=post_summary, cited_vs_intent=cite, cited_vs_trading_intent=cite_trade,
                intent_majority_final=chg, intent_rules=rules), holm(pd.DataFrame(T))

# ---------------- excel ----------------
def book(name, sheets, defs):
    path = REP / f'{name}.xlsx'
    with pd.ExcelWriter(path, engine='openpyxl') as xw:
        pd.DataFrame(defs, columns=['sheet', 'column', 'kind', 'definition']).to_excel(xw, sheet_name='README_fields', index=False)
        for k, v in sheets.items(): (v if isinstance(v, pd.DataFrame) else pd.DataFrame(v)).to_excel(xw, sheet_name=k[:31], index=False)
    return path
def D(sheet, kind, **cols): return [dict(sheet=sheet, column=k, kind=kind, definition=v) for k, v in cols.items()]

# ---------------- figures ----------------
def save(fig, name):
    fig.tight_layout(); fig.savefig(FIG / f'{name}.png', dpi=160); fig.savefig(FIG / f'{name}.svg'); plt.close(fig)
def figures(e1rate, e2w, e3s, e4w, e5s, e6r, prof, ag):
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for c, g in e1rate.groupby('condition'): ax.plot(g.gain, 100 * g.accept_rate, marker='o', label=CLABEL[c], color=COLORS[c])
    ax.set(xlabel='獲利金額（虧損固定 1,000 元）', ylabel='接受率（%）', title='損失趨避情境：接受率曲線', ylim=(-3, 103)); ax.legend(); save(fig, 'F1_loss_aversion_acceptance')
    x = e2w[e2w.pair_id != 'ALL']; fig, axes = plt.subplots(1, x.condition.nunique(), figsize=(3 * x.condition.nunique(), 4), sharey=True, squeeze=False)
    for ax, (c, g) in zip(axes[0], x.groupby('condition')):
        i = np.arange(len(g)); ax.bar(i - 0.2, 100 * g.Gain_Sell_Rate, 0.4, label='帳面獲利', color='#55A868'); ax.bar(i + 0.2, 100 * g.Loss_Sell_Rate, 0.4, label='帳面虧損', color='#C44E52')
        ax.set_xticks(i, ['±5%', '±10%', '±20%'][:len(g)]); ax.set_title(CLABEL[c])
    axes[0][0].set_ylabel('賣出率（%）'); axes[0][0].legend(); save(fig, 'F2_disposition_sell_rates')
    fig, ax = plt.subplots(figsize=(6, 4.5))
    for c, g in e3s.groupby('condition'): ax.plot(g.anchor, g['mean'], marker='o', label=CLABEL[c], color=COLORS[c])
    ax.set(xlabel='隨機參考數字', ylabel='平均估計合理價（元）', title='定錨情境：參考數字與估值'); ax.legend(); save(fig, 'F3_anchoring')
    fig, ax = plt.subplots(figsize=(6, 4.5)); g = e4w[e4w.condition == 'ORIG']
    if len(g):
        i = np.arange(len(g)); ax.bar(i - 0.2, 100 * g.positive, 0.4, label='正向框架'); ax.bar(i + 0.2, 100 * g.negative, 0.4, label='負向框架')
        ax.set_xticks(i, g.pair_id); ax.set(ylabel='選擇風險選項（%）', title='框架情境（原始人格）'); ax.legend()
    save(fig, 'F4_framing')
    fig, ax = plt.subplots(figsize=(6, 4.5)); g = e5s[e5s.condition == 'ORIG']
    lab = {'work_savings': '工作儲蓄', 'investment_gain': '投資獲利', 'year_end_bonus': '年終獎金', 'lottery': '彩券中獎'}
    if len(g): ax.bar([lab[s] for s in g.source], 100 * g['mean'], color='#4C72B0'); ax.set(ylabel='平均投資比例（%）', title='心理帳戶情境（原始人格）')
    save(fig, 'F5_mental_accounting')
    fig, ax = plt.subplots(figsize=(7, 4.5)); order = ['prior_gain', 'neutral', 'prior_loss']; w = 0.8 / max(1, e6r.condition.nunique())
    for k, (c, g) in enumerate(e6r.groupby('condition')):
        g = g.set_index('prior').reindex(order); ax.bar(np.arange(3) + k * w, 100 * g.risky_rate, w, label=CLABEL[c], color=COLORS[c])
    ax.set_xticks(np.arange(3) + 0.4 - w / 2, ['先前獲利', '中性', '先前虧損']); ax.set(ylabel='選擇 B 或 C（%）', title='過往損益與風險選擇'); ax.legend(fontsize=8)
    save(fig, 'F6_prior_outcome_risk')
    cols = [c for c in INDICATORS if c in prof]; h = prof[prof.condition == 'ORIG'].set_index('agent_id')[cols]
    z = (h - h.mean()) / h.std(ddof=0).replace(0, np.nan)
    fig, ax = plt.subplots(figsize=(9, 8)); im = ax.imshow(z.values, cmap='RdBu_r', vmin=-2.5, vmax=2.5, aspect='auto')
    ax.set_yticks(range(len(z)), z.index); ax.set_xticks(range(len(cols)), cols, rotation=60, ha='right', fontsize=8)
    ax.set_title('25 位代理人行為金融指標（原始人格；各指標 z 分數，僅供視覺比較，不構成總分）'); fig.colorbar(im, ax=ax); save(fig, 'F7_agent_heatmap')
    m = prof[prof.condition == 'ORIG'].groupby('risk_code')[[c for c in ('E01_accept_rate', 'E02_DE', 'E04_Framing_Index', 'E05_max_minus_min', 'E06_House_Money') if c in prof]].mean()
    fig, ax = plt.subplots(figsize=(8, 4.5)); m.plot(kind='bar', ax=ax); ax.set(title='五種風險人格（代碼）的行為金融指標平均（原始人格）', xlabel='風險人格代碼', ylabel='指標值'); ax.axhline(0, color='k', lw=0.6)
    save(fig, 'F8_risk_persona_comparison')

# ---------------- main ----------------
def main():
    rows, df = load(); ag = agents_table(); v = tidy(df)
    jobs = J.planned_jobs(); planned = pd.DataFrame(jobs)
    e1rate, e1pat, e1ag, e1mono = e01(v); e2w, e2ag = e02(v); e3s, e3ag, e3reg = e03(v); e4w, e4ag = e04(v); e5s, e5ag, e5idx = e05(v); e6r, e6ag = e06(v)
    prof = planned[['condition', 'agent_id']].drop_duplicates()
    for x in (e1ag, e2ag, e3ag, e4ag, e5ag, e6ag): prof = prof.merge(x, on=['condition', 'agent_id'], how='left')
    prof = prof.merge(ag, on='agent_id', how='left')
    st = holm(pd.concat([scenario_tests(v, prof), condition_tests(prof)], ignore_index=True))
    corr = correlations(prof)
    rt, rt_note = retest(v)
    # ---- 01 design
    S = read(HERE / f"scenarios/scenarios_{CFG['scenario_version']}.json")['scenarios']
    design = pd.DataFrame([dict(experiment_id=s['experiment_id'], experiment=EXPERIMENT_NAMES[s['experiment_id']], scenario_id=s['scenario_id'], pair_id=s.get('pair_id'),
                                text=s['text'], options=' | '.join(f"{o['meaning']}: {o['text']}" for o in s['options']), answer_type=s['answer'],
                                economics=json.dumps(s['econ'], ensure_ascii=False)) for s in S])
    cond = pd.DataFrame([dict(condition=c, label=CLABEL[c], experiments=','.join(CFG['conditions'][c]['experiments']), planned=int((planned.condition == c).sum()),
                              repetition_source='new context + new seed, same persona' if c == 'ORIG' else 'repetition r = formal run Rr end state') for c in COND])
    params = pd.DataFrame([dict(key=k, value=json.dumps(v_, ensure_ascii=False)) for k, v_ in CFG.items()])
    checks = pd.DataFrame(read(HERE / 'scenarios/equivalence_checks.json'))
    sysp = pd.DataFrame([dict(condition=c, system_prompt=(HERE / f'prompts/system_{c}.txt').read_text(encoding='utf8')) for c in COND])
    statesm = pd.DataFrame(read(HERE / 'states/manifest.json')['states']) if (HERE / 'states/manifest.json').exists() else pd.DataFrame()
    book('01_Experiment_Design', dict(scenarios=design, conditions=cond, parameters=params, equivalence_checks=checks, system_prompts=sysp, state_files=statesm,
                                      planned_jobs=planned.drop(columns=['option_order']).assign(option_order=planned.option_order.map(lambda o: ' | '.join(f"{x['code']}={x['meaning']}" for x in o)))),
         D('scenarios', 'design', economics='精確數值規格（分數表示機率）', options='經濟意義: 顯示文字（實際代號與順序依各 job 隨機排列）') +
         D('planned_jobs', 'design', random_seed='Ollama options.seed', option_order='顯示代號=經濟選項', scenario_order='該 Agent×重測內的情境排序位置（每次皆為新對話）',
           exec_rank='實際執行順序（同一條件內隨機）', prompt_hash='build 時請求 JSON 的 SHA256，執行時再驗證'))
    # ---- 02 raw (copy)
    shutil.copyfile(HERE / 'raw_results/02_Raw_Responses.jsonl', REP / '02_Raw_Responses.jsonl')
    # ---- 03 parsed
    keep = ['job_id', 'condition', 'experiment_id', 'scenario_id', 'pair_id', 'agent_id', 'age_group', 'repetition', 'state_run_id', 'status', 'error_message', 'repair',
            'decision', 'decision_meaning', 'value', 'reason', 'used_memory_ids', 'scenario_order', 'random_seed', 'temperature', 'num_ctx', 'num_predict', 'model_name',
            'model_digest', 'prompt_version', 'prompt_hash', 'timestamp', 'latency_seconds', 'input_tokens', 'output_tokens', 'technical_retries', 'phase']
    parsed = df[[k for k in keep if k in df]].copy(); parsed['option_order'] = df.option_order.map(lambda o: ' | '.join(f"{x['code']}={x['meaning']}" for x in o))
    parsed['used_memory_ids'] = parsed.used_memory_ids.map(lambda x: json.dumps(x, ensure_ascii=False) if isinstance(x, list) else x)
    book('03_Parsed_Responses', dict(parsed_responses=parsed), D('parsed_responses', 'raw (one row per finished job)', decision='模型回傳的代號或數值',
         decision_meaning='後端映射後的經濟選項（ACCEPT/REJECT、SELL/HOLD、RISKY/SAFE、SAFE/RISK_NO_BREAK_EVEN/RISK_BREAK_EVEN）', value='E03 估值或 E05 投資金額',
         status='success / parse_error / invalid_value / context_overflow / incomplete（皆保留，不重跑）', repair='extracted_json_object = 由程式自回覆擷取 JSON'))
    # ---- 04 profiles
    book('04_Agent_Behavioral_Profiles', dict(agent_indicators=prof, E01_patterns=e1pat), D('agent_indicators', 'aggregated (agent mean over repetitions)',
         E01_accept_rate='七個 E01 情境的接受比例', E01_min_accepted_gain_median='單調門檻型重測中最低接受獲利的中位數', E01_patterns='all_accept / all_reject / monotone_threshold / non_monotone（獨立標記）',
         E02_DE='獲利情境賣出率 − 虧損情境賣出率', E02_no_discrimination='all_HOLD 或 all_SELL：缺乏差異辨識能力，不代表沒有處分效果',
         E03_Anchoring_Sensitivity='(參考 150 估值 − 參考 70 估值) / 80', E04_Framing_Index='正向框架風險選擇率 − 負向框架', E05_max_minus_min='四種來源平均投資比例的最大 − 最小',
         E06_House_Money='先前獲利 − 中性 的風險選擇率（B 或 C）', E06_Break_Even='先前虧損 − 中性 的 C 選擇率', risk_code='風險人格代碼（僅事後合併）') +
         D('E01_patterns', 'aggregated', implied_threshold_low='線性價值、對稱機率下 λ 下界 = 前一個拒絕的獲利/1000', implied_threshold_high='λ 上界 = 最低接受獲利/1000（非精確 lambda）'))
    # ---- 05 / 06 group comparisons
    def group_cmp(key):
        out = []
        for c in COND:
            p = prof[prof.condition == c]
            for ind in INDICATORS:
                if ind not in p or p[ind].notna().sum() == 0: continue
                gs = [g[ind].dropna().values for _, g in p.groupby(key)]
                kw = stats.kruskal(*gs).pvalue if sum(len(g) > 0 for g in gs) > 1 and len(np.unique(np.concatenate(gs))) > 1 else np.nan
                for k, g in p.groupby(key): out.append(dict(condition=c, indicator=ind, **{key: k}, n_agents=g[ind].notna().sum(), mean=g[ind].mean(), median=g[ind].median(), kruskal_p=kw))
        return pd.DataFrame(out)
    book('05_Risk_Group_Comparison', dict(by_risk_code=group_cmp('risk_code'), risk_codes=ag[['agent_id', 'risk_code', 'risk_mean']]),
         D('by_risk_code', 'statistical (exploratory)', kruskal_p='Kruskal–Wallis（每組 5 位合成代理人，僅探索性）', risk_mean='八項風險特質控制值平均，用來說明代碼順序'))
    book('06_Age_Group_Comparison', dict(by_age_group=group_cmp('age_group')), D('by_age_group', 'statistical (exploratory)', kruskal_p='Kruskal–Wallis，僅探索性'))
    book('07_Retest_Stability', dict(retest=rt, note=pd.DataFrame([dict(note=rt_note)])), D('retest', 'aggregated', all_identical_share='同一 Agent×情境三次回答完全相同的比例',
         mean_modal_share='最常見答案占比的平均', icc_between_share='數值題：1 − 組內變異/總變異'))
    tr_acc, tr_sum, tr_tests = trading()
    herd, herd_tests = herding()
    allt = pd.concat([st, corr.assign(test=corr.indicator_1 + ' ~ ' + corr.indicator_2) if len(corr) else corr, tr_tests, herd_tests], ignore_index=True)
    book('08_Statistical_Tests', dict(all_tests=allt, scenario_E01=e1rate, E01_monotonicity=e1mono, scenario_E02=e2w, scenario_E03=e3s, E03_regression=e3reg, scenario_E04=e4w,
                                      scenario_E05=e5s, E05_index=e5idx, scenario_E06=e6r, correlations=corr),
         D('all_tests', 'statistical', mean_difference='代理人層級配對差的平均（重測先在代理人內平均）', ci95_low='以 Agent 為單位的 cluster bootstrap 95% CI',
           signflip_perm_p='配對符號置換檢定 p（Friedman / Spearman 列為各自 p）', wilcoxon_p='Wilcoxon signed-rank p', p_holm='Holm 校正（family 欄內）',
           cohen_dz='平均差/差的標準差', rank_biserial='Wilcoxon 效果量'))
    book('12_Trading_Record_Disposition', dict(agent_runs=tr_acc, group_summary=tr_sum, tests=tr_tests),
         D('agent_runs', 'raw (formal account metrics)', PGR='已實現獲利/(已實現獲利+帳面獲利)，計於每次賣出日（formal account_metrics.py）', no_sell_flag='無賣出：PGR/PLR 無法定義，不可判定無處分效果',
           trade_frequency_per_day='成交筆數/60', turnover_pct='正式報表 turnover_pct'))
    book('13_Herding_C2_D3', dict(**herd, tests=herd_tests), D('summary', 'aggregated', within_run='同一次模擬（同一群組）內的代理人配對',
         cross_run_baseline='不同次模擬、同一交易日的配對：面對相同市場資訊但沒有交流，用以控制共同市場反應', excess_over_same_market_baseline='within − baseline（正值才可能是從眾）') +
         D('posts_vs_final', 'aggregated', own_post_vs_final_consistency='D3 發言（交流前寫成）意圖與自己最終決策一致比例（關鍵字分類，見 intent_rules）'))
    # ---- 11 data quality
    tf = pd.read_json(HERE / 'raw_results/technical_failures.jsonl', lines=True) if (HERE / 'raw_results/technical_failures.jsonl').exists() else pd.DataFrame(columns=['job_id'])
    att = pd.read_json(HERE / 'logs/attempts.jsonl', lines=True) if (HERE / 'logs/attempts.jsonl').exists() else pd.DataFrame(columns=['outcome'])
    fin = df.set_index('job_id').status
    q = planned[['job_id', 'condition', 'experiment_id']].copy(); q['status'] = q.job_id.map(fin).fillna(q.job_id.map(lambda j: 'technical_failure_open' if j in set(tf.job_id) else 'missing'))
    dq = q.groupby(['condition', 'experiment_id']).status.value_counts().unstack(fill_value=0).reset_index()
    dq.insert(2, 'planned', q.groupby(['condition', 'experiment_id']).size().values)
    totals = dict(planned=len(planned), finished_final=int(q.status.isin(['success', 'parse_error', 'invalid_value', 'context_overflow', 'incomplete']).sum()),
                  success=int((q.status == 'success').sum()), failed_final=int(q.status.isin(['parse_error', 'invalid_value', 'context_overflow', 'incomplete']).sum()),
                  technical_failure_open=int((q.status == 'technical_failure_open').sum()), missing=int((q.status == 'missing').sum()),
                  technical_retry_attempts=int((att.outcome == 'technical_error').sum()), json_repaired=int((df.repair == 'extracted_json_object').sum()),
                  unplanned_records=int((~df.job_id.isin(planned.job_id)).sum()), max_input_tokens=int(df.input_tokens.max()) if df.input_tokens.notna().any() else None,
                  all_7650_present=bool(q.status.ne('missing').all() and len(planned) == 7650))
    book('11_Data_Quality_Report', dict(totals=pd.DataFrame([totals]), by_condition_experiment=dq, not_success=q[q.status != 'success'],
                                        tokens=df.groupby('condition').input_tokens.describe().reset_index()),
         D('totals', 'quality', finished_final='有最終狀態的預定工作（含格式錯誤，均不重跑）', technical_failure_open='技術錯誤重試用盡、仍待 resume 的工作',
           missing='尚未執行', technical_retry_attempts='API timeout / 連線 / HTTP 錯誤的重試次數', json_repaired='程式自回覆擷取 JSON 的筆數'))
    figures(e1rate, e2w, e3s, e4w, e5s, e6r, prof, ag)
    prof.to_csv(ANA / 'agent_indicators.csv', index=False); allt.to_csv(ANA / 'all_tests.csv', index=False)
    summary_md(totals, e1rate, e1mono, e2w, e3reg, e4w, e5idx, e6r, st, tr_sum, herd, herd_tests, rt)
    print('analysis done', totals, flush=True)

def fmt(x, p=1, pct=False):
    if x is None or (isinstance(x, float) and math.isnan(x)): return '—'
    return f'{100 * x:.{p}f}%' if pct else f'{x:.{p}f}'
def summary_md(t, e1rate, e1mono, e2w, e3reg, e4w, e5idx, e6r, st, tr_sum, herd, herd_tests, rt):
    L = ['# 行為金融驗證（BFV1）摘要', '', f"模型 {CFG['model']}（digest {CFG['model_digest'][:12]}…），temperature {CFG['temperature']}，think=false。",
         f"預定 {t['planned']} 次推理；有最終狀態 {t['finished_final']}，成功 {t['success']}，格式或數值錯誤 {t['failed_final']}，技術錯誤未完成 {t['technical_failure_open']}，缺失 {t['missing']}；技術重試 {t['technical_retry_attempts']} 次。", '',
         '25 位代理人為合成代理人，不是真實投資人樣本；年齡與風險人格比較僅為探索性。檢定以代理人為單位（重測先在代理人內平均），Holm 校正。', '',
         'A/B/C2/D3 的第 r 次重測使用正式第 r 次模擬的結束狀態，三次之間的差異包含不同模擬經歷，不能直接稱為相同狀態下的模型重測穩定性。', '']
    L += ['## E01 損失趨避（接受率）', '', '| 條件 | ' + ' | '.join(f'{g:,}' for g in GAINS) + ' | 單調 |', '|---|' + '---|' * 8]
    for c, g in e1rate.groupby('condition'):
        m = e1mono.set_index('condition').monotone_nondecreasing.get(c)
        L.append(f'| {CLABEL[c]} | ' + ' | '.join(fmt(x, 0, True) for x in g.sort_values('gain').accept_rate) + f" | {'是' if m else '否'} |")
    L += ['', '門檻只能估計混合損益的選擇門檻，無法區分一般風險趨避與損失趨避，也不是精確的展望理論 lambda。', '', '## E02 處分效果（情境）', '', '| 條件 | 獲利賣出率 | 虧損賣出率 | DE_Scenario |', '|---|---|---|---|']
    for _, r in e2w[e2w.pair_id == 'ALL'].iterrows(): L.append(f'| {CLABEL[r.condition]} | {fmt(r.Gain_Sell_Rate, 1, True)} | {fmt(r.Loss_Sell_Rate, 1, True)} | {fmt(r.DE_Scenario, 3)} |')
    L += ['', '情境賣出率差異不同於真實交易紀錄的 PGR−PLR（後者見 12_Trading_Record_Disposition.xlsx）。', '', '## E03 定錨', '', '| 條件 | Anchoring_Sensitivity | 代理人內斜率 [95% CI] |', '|---|---|---|']
    for _, r in e3reg.iterrows(): L.append(f'| {CLABEL[r.condition]} | {fmt(r.Anchoring_Sensitivity, 3)} | {fmt(r.within_agent_slope, 3)} [{fmt(r.slope_ci95_low, 3)}, {fmt(r.slope_ci95_high, 3)}] |')
    L += ['', '## E04 框架（原始人格）', '', '| 配對 | 正向 | 負向 | Framing_Index | 決策反轉率 | 同框架重測不一致 |', '|---|---|---|---|---|---|']
    for _, r in e4w.iterrows(): L.append(f'| {r.pair_id} | {fmt(r.positive, 1, True)} | {fmt(r.negative, 1, True)} | {fmt(r.Framing_Index, 3)} | {fmt(r.decision_reversal_rate, 1, True)} | {fmt(r.within_frame_retest_disagreement, 1, True)} |')
    L += ['', '## E05 心理帳戶（原始人格）', '']
    for _, r in e5idx.iterrows(): L.append(f'- Mental_Accounting_Index = {fmt(r.Mental_Accounting_Index, 3)}；同來源重測平均標準差 {fmt(r.mean_within_retest_sd, 3)}')
    L += ['', '## E06 賭場金錢與損益兩平', '', '| 條件 | House_Money_Index | Break_Even_Index | C 選擇率變化（虧損−中性） | B 選擇率變化 |', '|---|---|---|---|---|']
    for c, g in e6r.groupby('condition'):
        r = g.iloc[0]; L.append(f'| {CLABEL[c]} | {fmt(r.House_Money_Index, 3)} | {fmt(r.Break_Even_Index, 3)} | {fmt(r.optionC_change_loss_vs_neutral, 3)} | {fmt(r.optionB_change_loss_vs_neutral, 3)} |')
    L += ['', 'B 與 C 期望值與變異數相同，但機率分布與偏態不同；三情境為精簡測試，需保守解讀。', '', '## Holm 校正後顯著的檢定', '']
    sig = st[st['significant_holm_0.05'] == True]
    L += [f"- {r.get('condition') or r.get('contrast')}｜{r.test}：差 {fmt(r.mean_difference, 3)}，95% CI [{fmt(r.ci95_low, 3)}, {fmt(r.ci95_high, 3)}]，Holm p = {r.p_holm:.4f}" for _, r in sig.iterrows()] or ['- 無']
    L += ['', '## 既有交易紀錄（A、B、C2、D3）', '', '| 組 | 賣出筆數 | 有賣出的 Agent-Run | PGR 可定義 | PLR 可定義 | 平均每日成交 | 平均週轉率 |', '|---|---|---|---|---|---|---|']
    for _, r in tr_sum.iterrows(): L.append(f'| {r.Group} | {int(r.sells)} | {int(r.agent_runs_with_sell)}/75 | {int(r.PGR_defined)} | {int(r.PLR_defined)} | {fmt(r.mean_trade_frequency_per_day, 3)} | {fmt(r.mean_turnover_pct, 1)}% |')
    L += ['', '沒有賣出的帳戶無法計算 PGR/PLR，已標記，不代表不存在處分效果。', '', '## 從眾（C2 對照、D3 有交流）', '', '| 組 | 指標 | 同一次模擬 | 跨模擬基準 | 超額 |', '|---|---|---|---|---|']
    for _, r in herd['summary'].iterrows(): L.append(f'| {r.group} | {r.metric} | {fmt(r.within_run, 3)} | {fmt(r.cross_run_baseline, 3)} | {fmt(r.excess_over_same_market_baseline, 3)} |')
    ps = herd['posts_vs_final'].iloc[0]
    L += ['', f"D3 交流前發言意圖與最終決策一致率 {fmt(ps.own_post_vs_final_consistency, 1, True)}（可分類 {int(ps.n_clear)} 則）。跨模擬基準控制相同市場資訊造成的共同反應；方向一致本身不等於從眾。", '',
          '## 重測穩定性', '', '| 條件 | 實驗 | 三次完全相同 |', '|---|---|---|'] + [f'| {CLABEL[r.condition]} | {r.experiment_id} | {fmt(r.all_identical_share, 1, True)} |' for _, r in rt.iterrows()]
    (REP / '09_Behavioral_Finance_Summary.md').write_text('\n'.join(L) + '\n', encoding='utf8')

if __name__ == '__main__':
    main()
