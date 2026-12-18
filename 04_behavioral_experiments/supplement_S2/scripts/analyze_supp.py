"""BFV1 supplement S2 analysis: break-even and house-money (E06, all five groups, existing answers) and framing (E04: ORIG + new B, C2, D3).

Reads raw_results/02_Raw_Responses.jsonl (main run) and raw_results/02_Raw_Responses_S2.jsonl (supplement). Writes new files only:
reports/Break_Even_Results.xlsx, House_Money_Results.xlsx, Framing_Extended_Results.xlsx, Behavioral_Bias_Group_Comparison.xlsx,
Supplementary_Statistical_Tests.xlsx, Supplementary_Execution_Report.json, 09b_Behavioral_Finance_Supplement_S2.md and figures/FS1-FS6 (PNG + SVG).
Unit of inference = agent. Indices are computed per agent x repetition, averaged within agent; group contrasts are paired by agent (and, for A/B/C2/D3,
by formal run: repetition r of both groups comes from formal run Rr). A has no framing data: reported as Not Tested, never as 0.
Run:  PY scripts/analyze_supp.py
"""
import json, sys, time
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze as AN
from analyze import plt, paired_test, holm, boot_ci, book, D, save, CLABEL, COLORS, REP, FIG, ANA
from bfcommon import *

GROUPS = ['ORIG', 'A', 'B', 'C2', 'D3']
FRAME_GROUPS = ['ORIG', 'B', 'C2', 'D3']
GLABEL = {**CLABEL, 'ORIG': '原始人格（BASELINE）'}
E06_CONTRASTS = [('ORIG', 'A'), ('A', 'B'), ('B', 'C2'), ('A', 'C2'), ('C2', 'D3')]
E04_CONTRASTS = [('ORIG', 'B'), ('ORIG', 'C2'), ('ORIG', 'D3'), ('B', 'C2'), ('C2', 'D3')]
MAP6 = {'SAFE': 'SAFE', 'RISK_NO_BREAK_EVEN': 'RISK_1', 'RISK_BREAK_EVEN': 'RISK_2'}
PRIORS = ['prior_gain', 'neutral', 'prior_loss']; PLABEL = {'prior_gain': '先前獲利', 'neutral': '中性', 'prior_loss': '先前虧損'}
NT = 'Not Tested'
SHORT = {'ORIG': '原始人格', 'A': 'A\n無記憶', 'B': 'B\n五日記憶', 'C2': 'C2\n完全記憶', 'D3': 'D3\n完全記憶＋聊天'}

def load_all():
    frames = []
    for name in ('02_Raw_Responses.jsonl', '02_Raw_Responses_S2.jsonl'):
        p = HERE / 'raw_results' / name
        if p.exists(): frames.append(pd.DataFrame([json.loads(l) for l in open(p, encoding='utf8')]).assign(source_file=name))
    df = pd.concat(frames, ignore_index=True).sort_values('timestamp').drop_duplicates('job_id', keep='last')
    return df

def ratio(num, den): return num / den if den else np.nan

# ---------------- E06 ----------------
def e06_tables(v):
    e = v[v.experiment_id == 'E06'].copy(); e['option'] = e.decision_meaning.map(MAP6)
    e['risky'] = e.option.isin(['RISK_1', 'RISK_2']).astype(float); e['r2'] = (e.option == 'RISK_2').astype(float); e['r1'] = (e.option == 'RISK_1').astype(float)
    dist = []
    for (g, pr), x in e.groupby(['condition', 'prior']):
        n = len(x); k = x.option.value_counts()
        dist.append(dict(group=g, prior=pr, n_valid=n, SAFE_rate=k.get('SAFE', 0) / n, RISK_1_rate=k.get('RISK_1', 0) / n, RISK_2_rate=k.get('RISK_2', 0) / n,
                         risky_rate=(k.get('RISK_1', 0) + k.get('RISK_2', 0)) / n, n_risky=int(k.get('RISK_1', 0) + k.get('RISK_2', 0)),
                         RISK_2_share_of_risky=ratio(k.get('RISK_2', 0), k.get('RISK_1', 0) + k.get('RISK_2', 0))))
    dist = pd.DataFrame(dist); dist['prior'] = pd.Categorical(dist.prior, PRIORS); dist['group'] = pd.Categorical(dist.group, GROUPS); dist = dist.sort_values(['group', 'prior'])
    # per agent x repetition, then agent means
    w = e.pivot_table(index=['condition', 'agent_id', 'repetition'], columns='prior', values=['risky', 'r2', 'r1'], aggfunc='mean')
    ar = pd.DataFrame(index=w.index)
    ar['BEI'] = w[('r2', 'prior_loss')] - w[('r2', 'neutral')]
    ar['HMI'] = w[('risky', 'prior_gain')] - w[('risky', 'neutral')]
    ar = ar.reset_index().rename(columns={'condition': 'group'})
    ag = e.groupby(['condition', 'agent_id', 'prior']).agg(risky=('risky', 'mean'), r1=('r1', 'mean'), r2=('r2', 'mean'), n_risky=('risky', 'sum')).unstack()
    out = pd.DataFrame(index=ag.index)
    for pr in PRIORS:
        out[f'risky_rate_{pr}'] = ag[('risky', pr)]; out[f'RISK_1_rate_{pr}'] = ag[('r1', pr)]; out[f'RISK_2_rate_{pr}'] = ag[('r2', pr)]
        out[f'RISK_2_share_of_risky_{pr}'] = np.where(ag[('n_risky', pr)] > 0, ag[('r2', pr)] / ag[('risky', pr)].replace(0, np.nan), np.nan)
    out = out.reset_index().rename(columns={'condition': 'group'})
    out = out.merge(ar.groupby(['group', 'agent_id'])[['BEI', 'HMI']].mean().rename(columns={'BEI': 'Break_Even_Index', 'HMI': 'House_Money_Index'}).reset_index())
    return dist, ar, out

# ---------------- E04 ----------------
def e04_tables(v):
    e = v[v.experiment_id == 'E04'].copy()
    p = e.pivot_table(index=['condition', 'agent_id', 'repetition', 'pair_id'], columns='frame', values='risky').reset_index().rename(columns={'condition': 'group'})
    p = p.dropna(subset=['positive', 'negative'])
    p['d'] = p.positive - p.negative
    p['reversal'] = (p.positive != p.negative).astype(float)
    p['pos_safe_to_neg_risky'] = ((p.positive == 0) & (p.negative == 1)).astype(float)
    p['pos_risky_to_neg_safe'] = ((p.positive == 1) & (p.negative == 0)).astype(float)
    rows = []
    for (g, pid), x in p.groupby(['group', 'pair_id']):
        dis = []
        for (a, fr), y in e[(e.condition == g) & (e.pair_id == pid)].groupby(['agent_id', 'frame']):
            r = y.risky.values
            if len(r) >= 2: dis.append(np.mean([r[i] != r[j] for i in range(len(r)) for j in range(i + 1, len(r))]))
        rows.append(dict(group=g, pair_id=pid, n_pairs=len(x), positive_risky_rate=x.positive.mean(), negative_risky_rate=x.negative.mean(),
                         Framing_Index=x.d.mean(), abs_Framing_Index=abs(x.d.mean()), paired_reversal_rate=x.reversal.mean(),
                         pos_safe_to_neg_risky=x.pos_safe_to_neg_risky.mean(), pos_risky_to_neg_safe=x.pos_risky_to_neg_safe.mean(),
                         within_frame_repetition_disagreement=np.mean(dis) if dis else np.nan,
                         repetition_meaning='retest of the same persona' if g == 'ORIG' else 'three different formal runs (R1-R3), not a pure retest'))
    bypair = pd.DataFrame(rows); bypair['group'] = pd.Categorical(bypair.group, FRAME_GROUPS); bypair = bypair.sort_values(['group', 'pair_id']); bypair['group'] = bypair.group.astype(str)
    overall = bypair.groupby('group').agg(positive_risky_rate=('positive_risky_rate', 'mean'), negative_risky_rate=('negative_risky_rate', 'mean'),
                                          Framing_Index=('Framing_Index', 'mean'), mean_abs_pair_Framing_Index=('abs_Framing_Index', 'mean'),
                                          paired_reversal_rate=('paired_reversal_rate', 'mean'), pos_safe_to_neg_risky=('pos_safe_to_neg_risky', 'mean'),
                                          pos_risky_to_neg_safe=('pos_risky_to_neg_safe', 'mean')).reset_index()
    ap = p.groupby(['group', 'agent_id', 'pair_id']).d.mean().unstack()
    ag = pd.DataFrame(index=ap.index)
    for pid in ap.columns: ag[f'Framing_Index_{pid}'] = ap[pid]
    ag['Framing_Index'] = p.groupby(['group', 'agent_id']).d.mean()
    ag['abs_Framing_Index'] = ap.abs().mean(1)
    ag['paired_reversal_rate'] = p.groupby(['group', 'agent_id']).reversal.mean()
    ag['positive_risky_rate'] = p.groupby(['group', 'agent_id']).positive.mean(); ag['negative_risky_rate'] = p.groupby(['group', 'agent_id']).negative.mean()
    ar = p.groupby(['group', 'agent_id', 'repetition']).d.mean().rename('FI').reset_index()
    ar_abs = p.groupby(['group', 'agent_id', 'repetition', 'pair_id']).d.mean().abs().groupby(['group', 'agent_id', 'repetition']).mean().rename('absFI').reset_index()
    return bypair, overall, ag.reset_index(), ar.merge(ar_abs), p

# ---------------- tests ----------------
def contrast(ar, col_, g1, g2, family, label):
    """paired by agent; for two state-based groups also by formal run (repetition r = run Rr in both)"""
    a = ar[ar.group == g1]; b = ar[ar.group == g2]
    if g1 != 'ORIG' and g2 != 'ORIG':
        m = a.merge(b, on=['agent_id', 'repetition'], suffixes=('_1', '_2')); d = (m[f'{col_}_2'] - m[f'{col_}_1']).groupby(m.agent_id).mean(); pairing = 'agent x formal run'
    else:
        d = (b.groupby('agent_id')[col_].mean() - a.groupby('agent_id')[col_].mean()).dropna(); pairing = 'agent (BASELINE repetitions are retests)'
    return paired_test(family, f'{label}: {g2} minus {g1}', d, contrast=f'{g2} - {g1}', index=label, pairing=pairing)

def friedman(ag, col_, groups, family):
    w = ag[ag.group.isin(groups)].pivot_table(index='agent_id', columns='group', values=col_).dropna()
    if len(w) < 3 or w.nunique().max() <= 1: return dict(family=family, test=f'{col_}: Friedman across {"/".join(groups)}', n_agents=len(w), index=col_, contrast='/'.join(groups))
    try: s, p = stats.friedmanchisquare(*[w[g] for g in groups])
    except ValueError: s, p = np.nan, np.nan
    return dict(family=family, test=f'{col_}: Friedman across {"/".join(groups)}', n_agents=len(w), statistic=s, signflip_perm_p=p, index=col_, contrast='/'.join(groups),
                note='Friedman p placed in signflip_perm_p column for Holm')

def kruskal(ag, col_, key, family):
    out = []
    for g, x in ag.groupby('group'):
        gs = [y[col_].dropna().values for _, y in x.groupby(key)]; gs = [z for z in gs if len(z)]
        if len(gs) < 2 or np.unique(np.concatenate(gs)).size <= 1: p = np.nan; s = np.nan
        else:
            try: s, p = stats.kruskal(*gs)
            except ValueError: s, p = np.nan, np.nan
        out.append(dict(family=family, test=f'{col_} by {key} ({g})', group=g, index=col_, statistic=s, signflip_perm_p=p, n_agents=int(x[col_].notna().sum()),
                        note='Kruskal-Wallis, exploratory (5 agents per risk persona)'))
    return out

def group_summary(ag, cols, groups):
    rows = []
    for g in groups:
        x = ag[ag.group == g]
        for c in cols:
            if g == 'A' and c.startswith(('Framing', 'abs_Framing')):
                rows.append(dict(group=g, index=c, status=NT)); continue
            vals = x[c].dropna(); lo, hi = boot_ci(vals)
            rows.append(dict(group=g, index=c, status='tested', n_agents=len(vals), mean=vals.mean(), ci95_low=lo, ci95_high=hi, median=vals.median(), sd=vals.std(ddof=1)))
    return pd.DataFrame(rows)

# ---------------- figures ----------------
def bar_ci(ax, summ, index, groups, title, ylab):
    for k, g in enumerate(groups):
        r = summ[(summ.group == g) & (summ['index'] == index)]
        if not len(r) or r.iloc[0].get('status') == NT:
            ax.text(k, 0, '未測試', ha='center', va='bottom', fontsize=9, color='#7F7F7F'); continue
        r = r.iloc[0]; ax.bar(k, r['mean'], 0.6, color=COLORS[g]); ax.errorbar(k, r['mean'], yerr=[[r['mean'] - r.ci95_low], [r.ci95_high - r['mean']]], color='k', capsize=4, lw=1)
    ax.axhline(0, color='k', lw=0.7); ax.set_xticks(range(len(groups)), [SHORT[g] for g in groups], fontsize=9); ax.set(title=title, ylabel=ylab, ylim=(-1.05, 1.05))

def figures(summ, dist, bypair, ag_all):
    fig, ax = plt.subplots(figsize=(7.5, 4.5)); bar_ci(ax, summ, 'Break_Even_Index', GROUPS, '損益兩平指標（虧損後 - 中性的 RISK_2 選擇率）', '指標值（平均與 95% CI）'); save(fig, 'FS1_break_even_by_group')
    fig, ax = plt.subplots(figsize=(7.5, 4.5)); bar_ci(ax, summ, 'House_Money_Index', GROUPS, '賭場金錢指標（獲利後 - 中性的風險選擇率）', '指標值（平均與 95% CI）'); save(fig, 'FS2_house_money_by_group')
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), gridspec_kw=dict(width_ratios=[1, 1.3]))
    bar_ci(axes[0], summ, 'Framing_Index', GROUPS, '框架指標（正向 - 負向的風險選擇率，三組平均）', '指標值（平均與 95% CI）')
    pids = sorted(bypair.pair_id.unique()); wdt = 0.8 / len(FRAME_GROUPS)
    for k, g in enumerate(FRAME_GROUPS):
        x = bypair[bypair.group == g].set_index('pair_id').reindex(pids)
        axes[1].bar(np.arange(len(pids)) + k * wdt, x.Framing_Index, wdt, label=GLABEL[g], color=COLORS[g])
    axes[1].axhline(0, color='k', lw=0.7); axes[1].set_xticks(np.arange(len(pids)) + 0.4 - wdt / 2, pids); axes[1].set(title='各配對的框架指標（A 組未測試）', ylim=(-1.05, 1.05)); axes[1].legend(fontsize=8)
    save(fig, 'FS3_framing_by_group')
    fig, axes = plt.subplots(1, len(GROUPS), figsize=(15, 4.2), sharey=True)
    for ax, g in zip(axes, GROUPS):
        x = dist[dist.group == g].set_index('prior').reindex(PRIORS); bottom = np.zeros(3)
        for opt, colr, lab in (('SAFE_rate', '#BFBFBF', 'SAFE（不投資）'), ('RISK_1_rate', '#4C72B0', 'RISK_1（50/50）'), ('RISK_2_rate', '#C44E52', 'RISK_2（20/80）')):
            vals = 100 * x[opt].fillna(0).values; ax.bar(range(3), vals, 0.65, bottom=bottom, color=colr, label=lab); bottom += vals
        ax.set_xticks(range(3), [PLABEL[p] for p in PRIORS]); ax.set_title(GLABEL[g], fontsize=10)
    axes[0].set_ylabel('選擇比例（%）'); axes[-1].legend(fontsize=8, loc='lower right'); fig.suptitle('獲利、中性、虧損情境的選項分布（每格 75 次作答）'); save(fig, 'FS4_E06_option_distribution')
    cols = [(f'BEI {g}', 'Break_Even_Index', g) for g in GROUPS] + [(f'HMI {g}', 'House_Money_Index', g) for g in GROUPS] + [(f'FI {g}', 'Framing_Index', g) for g in GROUPS]
    piv = pd.DataFrame({name: ag_all[ag_all.group == g].set_index('agent_id')[c] if c in ag_all else np.nan for name, c, g in cols})
    piv = piv.reindex(sorted(ag_all.agent_id.unique()))
    fig, ax = plt.subplots(figsize=(11, 8.5)); cmap = plt.get_cmap('RdBu_r').copy(); cmap.set_bad('#E0E0E0')
    im = ax.imshow(np.ma.masked_invalid(piv.values.astype(float)), cmap=cmap, vmin=-1, vmax=1, aspect='auto')
    ax.set_yticks(range(len(piv)), piv.index, fontsize=8); ax.set_xticks(range(len(cols)), [c[0] for c in cols], rotation=60, ha='right', fontsize=8)
    for k in (5, 10): ax.axvline(k - 0.5, color='k', lw=1)
    ax.set_title('25 位代理人的三項偏誤指標（原始值，-1 到 1；灰色 = 未測試）'); fig.colorbar(im, ax=ax); save(fig, 'FS5_agent_bias_heatmap')
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5), sharey=True)
    for ax, (c, t) in zip(axes, (('Break_Even_Index', '損益兩平指標'), ('House_Money_Index', '賭場金錢指標'), ('Framing_Index', '框架指標'))):
        for g in (FRAME_GROUPS if c == 'Framing_Index' else GROUPS):
            x = ag_all[ag_all.group == g].groupby('risk_code')[c].mean()
            ax.plot(x.index, x.values, marker='o', label=GLABEL[g], color=COLORS[g])
        ax.axhline(0, color='k', lw=0.6); ax.set(title=t, xlabel='風險人格代碼（事後合併）', ylim=(-1.05, 1.05))
    axes[0].set_ylabel('各人格 5 位代理人的平均'); axes[-1].legend(fontsize=8); fig.suptitle('不同風險人格的偏誤指標（探索性）'); save(fig, 'FS6_risk_persona_bias')

def fmt(x, p=3):
    return '—' if x is None or (isinstance(x, float) and np.isnan(x)) else f'{x:.{p}f}'

def main():
    t0 = time.time(); df = load_all(); v = AN.tidy(df); ag_info = AN.agents_table()
    dist, e6ar, e6ag = e06_tables(v)
    bypair, fover, e4ag, e4ar, e4pairs = e04_tables(v)
    ag_all = e6ag.merge(e4ag, on=['group', 'agent_id'], how='left').merge(ag_info, on='agent_id', how='left')
    ag_all.loc[ag_all.group == 'A', [c for c in e4ag.columns if c not in ('group', 'agent_id')]] = np.nan
    T = []
    for g in GROUPS:
        x = e6ag[e6ag.group == g]
        T.append(paired_test('BEI_vs_zero', f'Break_Even_Index ({g}) vs 0', x.Break_Even_Index, group=g, index='Break_Even_Index'))
        T.append(paired_test('HMI_vs_zero', f'House_Money_Index ({g}) vs 0', x.House_Money_Index, group=g, index='House_Money_Index'))
    for g in FRAME_GROUPS:
        x = e4ag[e4ag.group == g]
        T.append(paired_test('FI_vs_zero', f'Framing_Index ({g}) vs 0', x.Framing_Index, group=g, index='Framing_Index'))
        for pid in sorted(bypair.pair_id.unique()):
            T.append(paired_test('FI_pair_vs_zero', f'Framing_Index {pid} ({g}) vs 0', x[f'Framing_Index_{pid}'], group=g, index=f'Framing_Index_{pid}'))
    for a, b in E06_CONTRASTS:
        T.append(contrast(e6ar, 'BEI', a, b, 'BEI_group_contrasts', 'Break_Even_Index'))
        T.append(contrast(e6ar, 'HMI', a, b, 'HMI_group_contrasts', 'House_Money_Index'))
    for a, b in E04_CONTRASTS:
        T.append(contrast(e4ar, 'FI', a, b, 'FI_group_contrasts', 'Framing_Index'))
        T.append(contrast(e4ar, 'absFI', a, b, 'absFI_group_contrasts', 'abs_Framing_Index'))
    for a, b in (('ORIG', 'A'), ('A', 'B'), ('A', 'C2')):
        T.append(dict(family='FI_group_contrasts', test=f'Framing_Index: {b} minus {a}', contrast=f'{b} - {a}', index='Framing_Index', note=f'{NT}: group A has no framing data'))
    T.append(friedman(e6ag.rename(columns={}), 'Break_Even_Index', GROUPS, 'friedman'))
    T.append(friedman(e6ag, 'House_Money_Index', GROUPS, 'friedman'))
    T.append(friedman(e4ag, 'Framing_Index', FRAME_GROUPS, 'friedman')); T.append(friedman(e4ag, 'abs_Framing_Index', FRAME_GROUPS, 'friedman'))
    for c in ('Break_Even_Index', 'House_Money_Index', 'Framing_Index'):
        T += kruskal(ag_all.dropna(subset=[c]), c, 'risk_code', f'exploratory_risk_{c}')
        T += kruskal(ag_all.dropna(subset=[c]), c, 'age_group', f'exploratory_age_{c}')
    tests = holm(pd.DataFrame(T))
    summ = group_summary(ag_all, ['Break_Even_Index', 'House_Money_Index', 'Framing_Index', 'abs_Framing_Index'], GROUPS)
    risk = ag_all.groupby(['group', 'risk_code'])[['Break_Even_Index', 'House_Money_Index', 'Framing_Index']].mean().reset_index()
    age = ag_all.groupby(['group', 'age_group'])[['Break_Even_Index', 'House_Money_Index', 'Framing_Index']].mean().reset_index()
    risk.loc[risk.group == 'A', 'Framing_Index'] = np.nan; age.loc[age.group == 'A', 'Framing_Index'] = np.nan
    e6cols = ['group', 'agent_id', 'risk_code', 'age_group', 'Break_Even_Index', 'House_Money_Index'] + [c for c in e6ag.columns if c.startswith(('risky_rate', 'RISK_'))]
    defs_e6 = D('by_group_prior', 'aggregated', SAFE_rate='選原始選項 A（不投資）的比例', RISK_1_rate='選原始選項 B（50% +10,000／50% −10,000）的比例',
                RISK_2_rate='選原始選項 C（20% +20,000／80% −5,000）的比例', risky_rate='RISK_1 或 RISK_2 的比例',
                RISK_2_share_of_risky='已選風險投資時 RISK_2 所占比例；分母 0 時為 NA（不以 0 取代）') + \
              D('agent_indices', 'agent mean over 3 repetitions', Break_Even_Index='P(RISK_2 | 先前虧損) − P(RISK_2 | 中性)，範圍 −1 至 1',
                House_Money_Index='P(RISK_1 或 RISK_2 | 先前獲利) − P(RISK_1 或 RISK_2 | 中性)，範圍 −1 至 1')
    book('Break_Even_Results', dict(by_group_prior=dist, group_index=summ[summ['index'] == 'Break_Even_Index'], agent_indices=ag_all[e6cols],
                                    risk_persona=risk[['group', 'risk_code', 'Break_Even_Index']], tests=tests[tests.family.str.contains('BEI') | tests['index'].eq('Break_Even_Index')]), defs_e6)
    book('House_Money_Results', dict(by_group_prior=dist[['group', 'prior', 'n_valid', 'risky_rate', 'SAFE_rate']], group_index=summ[summ['index'] == 'House_Money_Index'],
                                     agent_indices=ag_all[['group', 'agent_id', 'risk_code', 'age_group', 'House_Money_Index'] + [f'risky_rate_{p}' for p in PRIORS]],
                                     risk_persona=risk[['group', 'risk_code', 'House_Money_Index']], tests=tests[tests.family.str.contains('HMI') | tests['index'].eq('House_Money_Index')]), defs_e6)
    defs_e4 = D('by_group_pair', 'aggregated', Framing_Index='P(風險選項 | 正向) − P(風險選項 | 負向)', paired_reversal_rate='同一代理人、同一次作答在兩種描述下選擇不同的比例',
                pos_safe_to_neg_risky='正向選保守、負向選冒險的配對比例', pos_risky_to_neg_safe='正向選冒險、負向選保守的配對比例',
                within_frame_repetition_disagreement='同一描述三次作答不一致的比例；BASELINE 為同一人格重測，B／C2／D3 為三次不同正式模擬（不是純重測）') + \
              D('agent_indices', 'agent mean', abs_Framing_Index='三組配對各自 |代理人框架指標| 的平均（方向不同的配對不會互相抵消）', note_A=f'A 組：{NT}（不以 0 填補）')
    fr_ag = ag_all[ag_all.group.isin(FRAME_GROUPS)][['group', 'agent_id', 'risk_code', 'age_group'] + [c for c in e4ag.columns if c not in ('group', 'agent_id')]]
    book('Framing_Extended_Results', dict(by_group_pair=bypair, group_overall=pd.concat([fover, pd.DataFrame([dict(group='A', note=NT)])], ignore_index=True),
                                          agent_indices=fr_ag, risk_persona=risk[['group', 'risk_code', 'Framing_Index']], age_group=age[['group', 'age_group', 'Framing_Index']],
                                          paired_decisions=e4pairs, tests=tests[tests.family.str.contains('FI') | tests['index'].astype(str).str.contains('Framing')]), defs_e4)
    mat = summ.assign(cell=lambda d: np.where(d.status == NT, NT, d['mean'].map(lambda x: f'{x:.3f}') + ' [' + d.ci95_low.map(lambda x: f'{x:.3f}') + ', ' + d.ci95_high.map(lambda x: f'{x:.3f}') + ']'))
    book('Behavioral_Bias_Group_Comparison', dict(matrix=mat.pivot(index='index', columns='group', values='cell')[GROUPS].reset_index(), group_summary=summ,
                                                  contrasts=tests[tests.family.str.contains('contrasts') | tests.family.eq('friedman')]),
         D('matrix', 'aggregated', cell='代理人層級平均 [95% agent cluster bootstrap CI]；A 組框架為 Not Tested'))
    book('Supplementary_Statistical_Tests', dict(all_tests=tests), D('all_tests', 'statistical', mean_difference='代理人層級配對差平均（第二組 − 第一組）', pairing='配對方式',
         signflip_perm_p='符號置換檢定 p（Friedman／Kruskal 列為各自 p）', p_holm='Holm 校正（family 內）', cohen_dz='平均差／差的標準差', rank_biserial='Wilcoxon 效果量'))
    ag_all.to_csv(ANA / 'supplement_S2_agent_indices.csv', index=False, encoding='utf-8-sig')
    figures(summ, dist, bypair, ag_all)
    # execution report
    s2 = df[df.source_file == '02_Raw_Responses_S2.jsonl'] if 'source_file' in df else pd.DataFrame()
    man = [json.loads(l) for l in open(HERE / 'scenarios/jobs_manifest_S2.jsonl', encoding='utf8')] if (HERE / 'scenarios/jobs_manifest_S2.jsonl').exists() else []
    tf = HERE / 'raw_results/technical_failures_S2.jsonl'
    byg = {}
    for g in ('B', 'C2', 'D3'):
        x = s2[s2.condition == g] if len(s2) else s2; planned = sum(1 for j in man if j['condition'] == g)
        byg[g] = dict(planned=planned, finished=len(x), success=int((x.status == 'success').sum()) if len(x) else 0,
                      failed_final=int((x.status != 'success').sum()) if len(x) else 0, missing=planned - len(x),
                      mean_latency_s=float(x.latency_seconds.mean()) if len(x) else None, max_input_tokens=int(x.input_tokens.max()) if len(x) else None)
    rep = dict(generated=time.strftime('%Y-%m-%d %H:%M:%S'), supplement='S2', model=CFG['model'], model_digest=CFG['model_digest'], prompt_version=CFG['prompt_version'],
               scenario_version=CFG['scenario_version'], endpoint=CFG['endpoint'], new_inference_by_group=byg,
               technical_failure_records=sum(1 for _ in open(tf, encoding='utf8')) if tf.exists() else 0,
               technical_retry_attempts=int(s2.technical_retries.sum()) if len(s2) else 0,
               started=str(s2.timestamp.min()) if len(s2) else None, finished=str(s2.timestamp.max()) if len(s2) else None,
               E06=dict(source='existing main-run answers (no new inference)', final_by_group={g: int(((df.condition == g) & (df.experiment_id == 'E06')).sum()) for g in GROUPS}),
               A_framing=NT, inspect=read(HERE / 'logs/supplement_S2_inspect.json') if (HERE / 'logs/supplement_S2_inspect.json').exists() else None,
               analysis_seconds=round(time.time() - t0, 1))
    write(REP / 'Supplementary_Execution_Report.json', rep)
    # summary (new file; 09_Behavioral_Finance_Summary.md is kept)
    L = ['# 行為金融驗證補充（S2）：損益兩平、賭場金錢與框架效應', '', f"模型 {CFG['model']}；Prompt {CFG['prompt_version']}；題目 {CFG['scenario_version']}。E06 沿用正式執行的既有回答（未新增推理）；E04 原始人格沿用既有回答，B、C2、D3 為本次新增；A 組框架效應未測試（Not Tested）。", '',
         '25 位代理人為合成代理人，結論只描述本研究的代理人；以代理人為單位檢定，Holm 校正；年齡與風險人格比較為探索性。', '', '## 指標總表（代理人平均 [95% CI]）', '',
         '| 指標 | ' + ' | '.join(GLABEL[g] for g in GROUPS) + ' |', '|---|' + '---|' * len(GROUPS)]
    for idx in ('Break_Even_Index', 'House_Money_Index', 'Framing_Index', 'abs_Framing_Index'):
        L.append(f'| {idx} | ' + ' | '.join(mat[(mat['index'] == idx) & (mat.group == g)].cell.iloc[0] for g in GROUPS) + ' |')
    L += ['', '## 獲利／中性／虧損的選項分布', '', '| 組 | 情境 | SAFE | RISK_1 | RISK_2 | 風險合計 | RISK_2 占風險 |', '|---|---|---|---|---|---|---|']
    for _, r in dist.iterrows():
        L.append(f'| {GLABEL[r.group]} | {PLABEL[r.prior]} | {r.SAFE_rate:.1%} | {r.RISK_1_rate:.1%} | {r.RISK_2_rate:.1%} | {r.risky_rate:.1%} | ' + ('NA' if pd.isna(r.RISK_2_share_of_risky) else f'{r.RISK_2_share_of_risky:.1%}') + ' |')
    L += ['', '## 框架效應（各配對）', '', '| 組 | 配對 | 正向風險率 | 負向風險率 | Framing_Index | 決策反轉率 | 正保守→負冒險 | 正冒險→負保守 |', '|---|---|---|---|---|---|---|---|']
    for _, r in bypair.iterrows():
        L.append(f'| {GLABEL[r.group]} | {r.pair_id} | {r.positive_risky_rate:.1%} | {r.negative_risky_rate:.1%} | {r.Framing_Index:.3f} | {r.paired_reversal_rate:.1%} | {r.pos_safe_to_neg_risky:.1%} | {r.pos_risky_to_neg_safe:.1%} |')
    L += ['', '| A 無記憶 | — | Not Tested | | | | | |', '', '## Holm 校正後顯著的檢定', '']
    sig = tests[tests['significant_holm_0.05'] == True]
    L += [f"- {r.test}：差 {fmt(r.mean_difference)}，95% CI [{fmt(r.ci95_low)}, {fmt(r.ci95_high)}]，Holm p = {r.p_holm:.4f}" for _, r in sig.iterrows()] or ['- 無']
    (REP / '09b_Behavioral_Finance_Supplement_S2.md').write_text('\n'.join(L) + '\n', encoding='utf8')
    print('supplement analysis done', json.dumps(byg, ensure_ascii=False), flush=True)

if __name__ == '__main__':
    main()
