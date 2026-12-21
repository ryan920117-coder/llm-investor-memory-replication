import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt, numpy as np
plt.rcParams['font.family'] = ['Microsoft JhengHei']; plt.rcParams['axes.unicode_minus'] = False
G = ['A 無記憶', 'B 五日記憶', 'C2 完全記憶', 'D3 完全記憶＋聊天']; C = ['#8C8C8C', '#4C72B0', '#DD8452', '#937860']
# Fig 1: timing of trades and verbatim reasons
fig, ax = plt.subplots(1, 2, figsize=(10, 3.9))
d1 = [69, 72, 72, 67]; later = [120, 17, 6, 8]; x = np.arange(4)
ax[0].bar(x - 0.2, d1, 0.4, label='第 1 日', color='#BFBFBF'); ax[0].bar(x + 0.2, later, 0.4, label='第 2–60 日', color='#C44E52')
for i in range(4): ax[0].text(x[i] + 0.2, later[i] + 2, str(later[i]), ha='center', fontsize=9)
ax[0].set_xticks(x, ['A', 'B', 'C', 'D']); ax[0].set_ylabel('買賣委託筆數（3 Run 合計）'); ax[0].set_title('(a) 買賣委託時點'); ax[0].legend(frameon=False)
rep = [4.1, 66.7, 53.6, 13.2]
ax[1].bar(x, rep, 0.55, color=C)
for i in range(4): ax[1].text(x[i], rep[i] + 1.5, f'{rep[i]}%', ha='center', fontsize=9)
ax[1].set_xticks(x, ['A', 'B', 'C', 'D']); ax[1].set_ylim(0, 80); ax[1].set_ylabel('理由與前一天一字不差（%）'); ax[1].set_title('(b) 決策理由的重複')
for a in ax: a.spines[['top', 'right']].set_visible(False)
fig.tight_layout(); fig.savefig('figs/fig1_timing_inertia_v2.png', dpi=200); plt.close(fig)
