# Figure 1 (V3): how each target level reached the G&L target, and final G&L vs KYC (Questionnaire_Validation_V3 final versions).
import json, numpy as np, matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams['font.family'] = ['Microsoft JhengHei']; plt.rcParams['axes.unicode_minus'] = False
d = json.load(open('v3_scores.json')); G = np.array(d['G']).mean(1); K = np.array(d['K']).mean(1); lv = np.array(d['lv']); ph = np.array(d['phase'])
fig, ax = plt.subplots(1, 2, figsize=(10, 3.9)); x = np.arange(1, 6)
parts = [('original', '原始版本即達標', '#4C72B0'), ('V2_clarification', '事實澄清後達標', '#8EA9DB'), ('V3_redesign', '改寫偏好段落後達標', '#DD8452')]
bottom = np.zeros(5)
for key, lab, c in parts:
    n = np.array([((lv == L) & (ph == key)).sum() for L in x]); ax[0].bar(x, n, 0.6, bottom=bottom, color=c, label=lab)
    for L, v, b in zip(x, n, bottom):
        if v: ax[0].text(L, b + v / 2, str(v), ha='center', va='center', color='white', fontsize=9)
    bottom += n
ax[0].set_xticks(x, [f'PR{L}' for L in x]); ax[0].set_ylim(0, 6.2); ax[0].set_ylabel('人數（每級 5 位）')
ax[0].set_title('(a) G&L 迭代校正：三次皆符合目標才凍結'); ax[0].legend(frameon=False, fontsize=8, ncol=3, loc='upper center')
CL = ['#2E5A87', '#6A9AC4', '#9E9E9E', '#E0A458', '#C44E52']
for L in x:
    m = lv == L; ax[1].scatter(K[m], G[m], s=36, color=CL[L - 1], label=f'PR{L}', edgecolor='white', linewidth=0.5)
for v in (18.5, 22.5, 28.5, 32.5): ax[1].axhline(v, color='#BBBBBB', ls='--', lw=0.8)
for v in (8.5, 15.5, 22.5, 30.5): ax[1].axvline(v, color='#DDDDDD', ls=':', lw=0.8)
for v, t in ((4.5, 'PR1'), (12, 'PR2'), (19, 'PR3'), (26.5, 'PR4'), (34, 'PR5')): ax[1].text(v, 41.5, t, ha='center', fontsize=8, color='#777777')
ax[1].set_xlim(0, 37); ax[1].set_ylim(12, 43)
ax[1].set_xlabel('凱基 KYC 三次平均（點線為 PR 分界）'); ax[1].set_ylabel('G&L 三次平均（虛線為 PR 分界）')
ax[1].set_title('(b) 交叉驗證：Spearman ρ = 0.759'); ax[1].legend(frameon=False, fontsize=8, loc='lower right')
for a in ax: a.spines[['top', 'right']].set_visible(False)
fig.tight_layout(); fig.savefig('figs/fig0_persona_v3.png', dpi=200); plt.close(fig); print('ok')
