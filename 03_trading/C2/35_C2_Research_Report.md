# C2 組研究報告（完全記憶，無聊天）

## 記憶使用

                Group  agent_days  mean_memories_offered  mean_memories_cited  share_days_citing_any  memory_citation_rate  mean_reflections_offered  reflection_citation_rate
C (FinMem 5 日工作記憶＋檢索)        4500                  3.406             1.126889               0.672444              0.330854                       1.5                  0.715111
            C2 (完全記憶)        4500                  2.500             1.105333               0.496889              0.442133                       2.5                  0.442133

依決策日（C2 每日 75 個 Agent-Day；C_ 欄為 C 組同日）：

 Day  history_days  reflections_offered  reflections_cited  share_citing_any  prompt_tokens_mean  prompt_tokens_max  C_memories_cited  C_share_citing_any
   1           0.0                  0.0           0.000000          0.000000         1413.080000               1429          0.000000            0.000000
  10           9.0                  0.0           0.000000          0.000000         3203.626667               3355          0.000000            0.000000
  20          19.0                  1.0           0.533333          0.533333         5540.400000               5881          0.840000            0.613333
  30          29.0                  2.0           1.186667          0.706667         7888.706667               8466          1.306667            0.760000
  40          39.0                  3.0           1.573333          0.600000        10211.080000              11061          1.413333            0.773333
  50          49.0                  4.0           1.613333          0.520000        12536.133333              13756          1.546667            0.826667
  60          59.0                  5.0           1.826667          0.506667        14874.066667              16311          1.786667            0.946667

依反思年齡：

age_bin  offered  citations  mean_original_age  cited_per_offered
    0-5     2250       1345           2.500000           0.597778
   6-10     1800        927           7.916667           0.515000
  11-20     2925       1269          15.384615           0.433846
  21-30     2175        827          25.344828           0.380230
  31-40     1425        425          35.263158           0.298246
  41-59      675        181          45.000000           0.268148

## prompt 長度

scope    n        mean    p50      p99   max  limit  max_share
  all 4500 8160.856000 8066.5 15460.05 16311  32000   0.509719
   R1 1500 8148.486000 8068.5 15496.13 16103  32000   0.503219
   R2 1500 8216.453333 8112.0 15600.48 16311  32000   0.509719
   R3 1500 8117.628667 7992.0 15174.56 15860  32000   0.495625

## 行動分布

Group      BUY     HOLD     SELL
    A 0.042000 0.958000      NaN
    B 0.019556 0.980222 0.000222
    C 0.020000 0.979778 0.000222
   C2 0.017333 0.982667      NaN
   D1 0.016222 0.983778      NaN
   D2 0.008667 0.991333      NaN

## 群體一致度（每 Run 每日 25 人；同法計算）

Group  pair_same_action  pair_same_action_symbol_trading  largest_action_share  hold_share  buy_share  sell_share
    A          0.945889                         0.441918              0.972000    0.958000   0.042000    0.000000
    B          0.991407                         0.560559              0.995556    0.980222   0.019556    0.000222
    C          0.989370                         0.556544              0.994667    0.979778   0.020000    0.000222
   D1          0.998222                         0.549517              0.999111    0.983778   0.016222    0.000000
   D2          0.987963                         1.000000              0.991333    0.991333   0.008667    0.000000
   C2          0.996000                         0.560386              0.998000    0.982667   0.017333    0.000000

## C/C2 配對（同一 Agent、Run、交易日；推論單位為人格）

- C2 minus C cumulative_return_pct: 平均差 0.029，95% CI [-0.053, 0.107]，cluster p 0.4910
- C2 minus C max_drawdown_pct: 平均差 0.017，95% CI [-0.023, 0.060]，cluster p 0.4304
- C2 minus C risk_annual_pct: 平均差 0.053，95% CI [-0.171, 0.257]，cluster p 0.6417
- C2 minus C trade_induced_pp: 平均差 -0.001，95% CI [-0.008, 0.004]，cluster p 0.8315
- C2 minus C filled_orders: 平均差 -0.173，95% CI [-0.573, 0.133]，cluster p 0.3739
- C2 minus C turnover_pct: 平均差 0.111，95% CI [-1.220, 1.055]，cluster p 0.8610
- C2 minus C stock_pct: 平均差 0.000，95% CI [0.000, 0.000]，cluster p NA
- C2 minus C equity_etf_pct: 平均差 0.145，95% CI [-0.522, 0.741]，cluster p 0.6698
- C2 minus C cash_pct: 平均差 -0.423，95% CI [-1.059, 0.284]，cluster p 0.2443
- C2 minus C Sharpe: 平均差 -0.101，95% CI [-0.287, 0.060]，cluster p 0.4513
- C2 minus C Delta_RPI: 平均差 0.000，95% CI [-0.000, 0.000]，cluster p 0.5032

依期間（C2 減 C）：

period  risk_annual_pct_diff  trade_induced_pp_diff  cumulative_return_pct_diff  drawdown_pct_diff  return_daily_pct_diff  stock_pct_diff  stock_etf_pct_diff  bond_etf_pct_diff  cash_pct_diff  turnover_pct_diff  largest_security_pct_diff  RPI_diff  same_action
 early              0.099820               0.005414                    0.008242           0.003644               0.001153             0.0            0.267420           0.277933      -0.548349           0.029566                   0.545353  0.000007     0.994667
  late             -0.012172              -0.003247                    0.024812          -0.000519               0.000406             0.0           -0.032846           0.279285      -0.246439          -0.012219                   0.322952  0.000044     0.994000
middle              0.071214              -0.004417                    0.018174           0.005740              -0.000091             0.0            0.199206           0.276279      -0.475570          -0.011819                   0.475485  0.000008     0.993333

## D2/C2 配對

- C2 minus D2 cumulative_return_pct: 平均差 1.025，95% CI [0.484, 1.934]，cluster p 0.0234
- C2 minus D2 max_drawdown_pct: 平均差 0.772，95% CI [0.366, 1.450]，cluster p 0.0236
- C2 minus D2 risk_annual_pct: 平均差 2.819，95% CI [1.339, 5.222]，cluster p 0.0213
- C2 minus D2 trade_induced_pp: 平均差 0.043，95% CI [0.020, 0.082]，cluster p 0.0251
- C2 minus D2 filled_orders: 平均差 0.520，95% CI [0.293, 0.733]，cluster p 0.0001
- C2 minus D2 turnover_pct: 平均差 8.163，95% CI [4.237, 14.926]，cluster p 0.0167
- C2 minus D2 stock_pct: 平均差 0.000，95% CI [0.000, 0.000]，cluster p NA
- C2 minus D2 equity_etf_pct: 平均差 7.982，95% CI [3.832, 14.895]，cluster p 0.0195
- C2 minus D2 cash_pct: 平均差 -8.459，95% CI [-15.222, -4.497]，cluster p 0.0131
- C2 minus D2 Sharpe: 平均差 0.040，95% CI [-0.074, 0.194]，cluster p 0.2960
- C2 minus D2 Delta_RPI: 平均差 0.000，95% CI [0.000, 0.000]，cluster p 0.0592

## A/B/C/D1/D2/C2 平均

Group  cumulative_return_pct  max_drawdown_pct  risk_annual_pct  volatility_daily_pct  filled_orders  turnover_pct  cash_pct  stock_pct  equity_etf_pct  bond_etf_pct   Sharpe  trade_induced_pp  Delta_RPI
    A               1.177242          1.046260         4.130253              0.205846       2.386667     13.104810 88.118415   3.726401        7.673376      0.468935 0.151163          0.073865   0.000000
    B               1.137081          1.280758         4.761081              0.250282       1.040000     13.506797 86.520459   6.604174        6.396196      0.465143 0.028623          0.076617   0.000060
    C               1.094053          0.835919         3.062738              0.155662       1.213333      8.941063 91.130933   0.000000        8.669663      0.183708 2.007751          0.049118   0.000022
   D1               1.133199          0.851297         3.115614              0.159358       0.973333      8.656848 91.046941   0.000000        8.852960      0.083744 2.177817          0.048011   0.000076
   D2               0.098586          0.081429         0.296658              0.014936       0.520000      0.888981 99.166833   0.000000        0.832141      0.000000 1.737475          0.005025   0.000011
   C2               1.123390          0.853350         3.115692              0.159210       1.040000      9.051615 90.707480   0.000000        8.814257      0.461540 1.874642          0.048368   0.000059

## 限制

- 三個 Run 共用同一市場路徑；Agent-Day 不是獨立樣本。
- C2 的 num_ctx／num_predict 與 C 不同（32768／768 vs 4096／384）；C/C2 差異同時包含記憶方式與此設定，無法完全分離。
- C2 的過去交易日以完整紀錄列出、不另給記憶 ID，因此 C2 只能引用反思；C 可引用事件與反思。兩組「引用率」定義範圍不同，僅供描述。
- 多重比較未校正的 p 值僅供探索。
