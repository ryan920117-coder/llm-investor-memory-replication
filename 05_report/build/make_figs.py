import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt, numpy as np
plt.rcParams['font.family'] = ['Microsoft JhengHei']; plt.rcParams['axes.unicode_minus'] = False
G = ['A 無記憶', 'B 五日記憶', 'C2 完全記憶', 'D3 完全記憶＋聊天']; C = ['#8C8C8C', '#4C72B0', '#DD8452', '#937860']
# Fig 1: timing of trades and verbatim reasons
fig, ax = plt.subplots(1, 2, figsize=(10, 3.9))
d1 = [69, 72, 72, 67]; later = [120, 17, 6, 8]; x = np.arange(4)
ax[0].bar(x - 0.2, d1, 0.4, label='第 1 日', color='#BFBFBF'); ax[0].bar(x + 0.2, later, 0.4, label='第 2–60 日', color='#C44E52')
for i in range(4): ax[0].text(x[i] + 0.2, later[i] + 2, str(later[i]), ha='center', fontsize=9)
ax[0].set_xticks(x, ['A', 'B', 'C2', 'D3']); ax[0].set_ylabel('成交次數（3 Run 合計）'); ax[0].set_title('(a) 交易時點'); ax[0].legend(frameon=False)
rep = [4.1, 66.7, 53.6, 13.2]
ax[1].bar(x, rep, 0.55, color=C)
for i in range(4): ax[1].text(x[i], rep[i] + 1.5, f'{rep[i]}%', ha='center', fontsize=9)
ax[1].set_xticks(x, ['A', 'B', 'C2', 'D3']); ax[1].set_ylim(0, 80); ax[1].set_ylabel('理由與前一天一字不差（%）'); ax[1].set_title('(b) 決策理由的重複')
for a in ax: a.spines[['top', 'right']].set_visible(False)
fig.tight_layout(); fig.savefig('figs/fig1_timing_inertia.png', dpi=200); plt.close(fig)
# Fig 2: holding-days by unrealized P&L bucket (read-only check of formal records), sells annotated
lab = ['<-10%', '-10~-5%', '-5~-2%', '-2~0%', '0~2%', '2~5%', '5~10%', '10~20%', '>20%']
hd = {'A': [37, 672, 820, 544, 317, 816, 901, 493, 10], 'B': [46, 722, 724, 443, 261, 705, 836, 449, 0],
      'C2': [1, 128, 266, 224, 384, 1022, 1490, 733, 0], 'D3': [2, 161, 126, 96, 338, 1044, 1400, 786, 0]}
fig, ax = plt.subplots(figsize=(10, 3.8)); w = 0.2; x = np.arange(len(lab))
for k, (g, c) in enumerate(zip(hd, C)): ax.bar(x + (k - 1.5) * w, hd[g], w, label=G[k], color=c)
ax.set_xticks(x, lab); ax.set_xlabel('持股的帳面盈虧（相對含手續費成本）'); ax.set_ylabel('持股日數')
ax.set_title('各帳面盈虧區間的持股日數：四組合計 17,997 個持股日，只有 1 次賣出（B 組，-5~-2%）')
ax.legend(frameon=False, ncol=4, fontsize=9); ax.spines[['top', 'right']].set_visible(False)
fig.tight_layout(); fig.savefig('figs/fig2_pnl_hold.png', dpi=200); plt.close(fig)
print('ok')
