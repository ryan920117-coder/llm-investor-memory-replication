# D3 組研究報告（完全記憶＋不擋群組聊天）

## 記憶使用

                Group  agent_days  mean_memories_offered  mean_memories_cited  share_days_citing_any  memory_citation_rate  mean_reflections_offered  reflection_citation_rate
C (FinMem 5 日工作記憶＋檢索)        4500                  3.406             1.126889               0.672444              0.330854                       1.5                  0.715111
        C2 (完全記憶，無聊天)        4500                  2.500             1.105333               0.496889              0.442133                       2.5                  0.442133
       D3 (完全記憶＋不擋聊天)        4500                  2.500             1.416444               0.818444              0.566578                       2.5                  0.566578

依決策日（D3 每日 75 個 Agent-Day；C2_ 欄為 C2 同日）：

 Day  history_days  reflections_offered  reflections_cited  share_citing_any  prompt_tokens_mean  prompt_tokens_max  C2_share_citing_any  C2_prompt_tokens_max
   1           0.0                  0.0           0.000000          0.000000         2929.200000               2991             0.000000                  1429
  10           9.0                  0.0           0.000000          0.000000         5595.093333               6993             0.000000                  3355
  20          19.0                  1.0           0.773333          0.773333         9455.746667              12263             0.533333                  5881
  30          29.0                  2.0           1.373333          1.000000        13288.306667              17339             0.706667                  8466
  40          39.0                  3.0           2.133333          1.000000        17131.866667              22206             0.600000                 11061
  50          49.0                  4.0           1.600000          1.000000        20993.986667              27139             0.520000                 13756
  60          59.0                  5.0           2.333333          1.000000        24830.493333              32180             0.506667                 16311

依反思年齡：

age_bin  offered  citations  mean_original_age  cited_per_offered
    0-5     2250       2091           2.500000           0.929333
   6-10     1800       1517           7.916667           0.842778
  11-20     2925       1500          15.384615           0.512821
  21-30     2175        790          25.344828           0.363218
  31-40     1425        354          35.263158           0.248421
  41-59      675        122          45.000000           0.180741

聊天記憶：

 chat_memories_created  agent_days_citing  equal                                                                                    note
                  3613               3613   True 完全記憶下，引用過的群組訊息寫成 C{日} 聊天記憶，並列在之後每一天「過去所有交易日的個人經驗」該日紀錄（當日引用的群組訊息）；不另給記憶 ID，因此沒有聊天記憶的引用率。

## prompt 長度

                        scope    n         mean     p50      p99   max  limit  max_share
              D3 decision all 4500 13702.529333 13296.0 27357.30 32180  64768   0.496850
               D3 decision R1 1500 14572.669333 14178.5 28970.88 32180  64768   0.496850
               D3 decision R2 1500 13348.138667 12877.0 26752.30 28620  64768   0.441885
               D3 decision R3 1500 13186.780000 12885.0 26089.88 27821  64768   0.429549
C2 decision all (limit 32000) 4500  8160.856000  8066.5 15460.05 16311  64768   0.251837
                  D3 post all 4500 11937.353333 11540.0 25572.03 30393  64768   0.469260

## 發言與曝光

               layer  count  difference_from_previous                                                    reason
            0 理論訊息位置 108000                       NaN                       25 觀察者 × 60 交易日 × 3 Run × 其他 24 位成員
          0b 實際呈現的位置 108000                       0.0                                          快照實際呈現的列數；差額表示缺漏
         1 有效發言（作者端）   4500                       NaN                     4,500 則發言中通過格式與內容檢查者；每則有效發言被其他 24 人看到
2 實際送進 prompt 的可引用訊息 108000                       0.0 未通過檢查或無有效發言者只顯示「（訊息未通過檢查）」或「（無有效發言）」，沒有訊息 ID；應等於有效發言 × 24
         3 模型明確且有效引用  10585                  -97415.0                    未被列入 used_chat_message_ids 的訊息；不代表未受影響

D2 與 D3 聊天比較：

                     Group D2 (FinMem 5 日＋過濾聊天) D3 (完全記憶＋不擋聊天)
                     posts                 4500           4500
               valid_posts                 4038           4500
            filtered_posts                  462              0
             invalid_posts                    0              0
          messages_offered                96912         108000
            messages_cited                 9024          10585
     message_citation_rate             0.093115       0.098009
  agent_days_with_messages                 4500           4500
         agent_days_citing                 3013           3613
  agent_day_citation_share             0.669556       0.802889
 mean_cited_per_citing_day             2.995022       2.929698
             days_at_cap_5                  179            282
     invalid_citation_days                    0              0
           post_chars_mean            52.191679      55.394667
    post_prompt_tokens_max                 4012          30393
decision_prompt_tokens_max                 5798          32180

最常被引用的作者（前 5）：

author_id  valid_posts  times_cited  distinct_citers  citation_rate
      A07          180         2360               24       0.546296
      A15          180         2085               24       0.482639
      A02          180         1176               24       0.272222
      A23          180         1158               23       0.268056
      A17          180          669               24       0.154861

## 與同日作者行動的相似度（描述性）

 pairs  same_action_all  pairs_author_trade  same_action_author_trade  same_action_and_symbol_author_trade  pairs_both_trade  same_symbol_both_trade  own_hold_share  author_hold_share                 Group
 10585         0.996316                  81                  0.839506                             0.814815                68                0.970588        0.991120           0.992348    D3 觀察者 vs 其引用訊息的作者
 97415         0.992968                1719                  0.796975                             0.595695              1370                0.747445        0.982487           0.982354   D3 觀察者 vs 看到但未引用的作者
108000         0.993296                1800                  0.798889                             0.605556              1438                0.757997        0.983333           0.983333   D3 全部成員配對（同 Run 同日）
108000         0.996000                1872                  0.884615                             0.495726              1656                0.560386        0.982667           0.982667 C2 全部成員配對（完全記憶、無社交資訊）
108000         0.987963                 936                  0.305556                             0.305556               286                1.000000        0.991333           0.991333             D2 全部成員配對
108000         0.989370                2184                  0.737179                             0.408425              1610                0.554037        0.979778           0.979778       C 全部成員配對（無社交資訊）

作者與觀察者同日都看過群組後才決策，無法分辨誰影響誰；C2 成員配對（同樣完全記憶、無社交資訊）是最接近的基準。

## 行動分布

Group      BUY     HOLD     SELL
    A 0.042000 0.958000      NaN
    B 0.019556 0.980222 0.000222
    C 0.020000 0.979778 0.000222
   C2 0.017333 0.982667      NaN
   D1 0.016222 0.983778      NaN
   D2 0.008667 0.991333      NaN
   D3 0.016667 0.983333      NaN

依期間的買賣次數（3 Run 合計）：

Group action  day 1  days 2-20  days 21-40  days 41-60
    A    BUY   69.0       60.0        35.0        25.0
    B    BUY   72.0       12.0         2.0         2.0
    B   SELL    0.0        1.0         0.0         0.0
    C    BUY   71.0        4.0         9.0         6.0
    C   SELL    0.0        0.0         0.0         1.0
   C2    BUY   72.0        3.0         1.0         2.0
   D1    BUY   72.0        1.0         0.0         0.0
   D2    BUY   30.0        6.0         0.0         3.0
   D3    BUY   67.0        6.0         2.0         0.0

## 理由重複（第 2–60 日，與同一 Agent 前一日比較）

Group  agent_days  identical_pct  sim_ge_08_pct  mean_similarity  holdhold_days  holdhold_identical_pct  distinct_reasons_per_agent_run  buys_after_day1  sells_after_day1
    A        4425       4.090395      13.649718         0.449608           4164                4.322767                       39.573333              120                 0
    B        4425      66.734463      82.824859         0.911981           4330               68.083141                       15.466667               16                 1
    C        4425      62.305085      83.909605         0.915825           4314               63.908206                       19.946667               19                 1
   D1        4425      60.677966      81.536723         0.907539           4351               61.709952                       20.040000                1                 0
   D2        4425      13.468927      68.474576         0.846542           4377               13.616632                       48.866667                9                 0
   C2        4425      53.604520      80.067797         0.895642           4341               54.641788                       23.426667                6                 0
   D3        4425      13.220339      53.220339         0.784961           4342               13.450023                       47.240000                8                 0

## 群體一致度（每 Run 每日 25 人；同法計算）

Group  pair_same_action  pair_same_action_symbol_trading  largest_action_share  hold_share  buy_share  sell_share
    A          0.945889                         0.441918              0.972000    0.958000   0.042000    0.000000
    B          0.991407                         0.560559              0.995556    0.980222   0.019556    0.000222
    C          0.989370                         0.556544              0.994667    0.979778   0.020000    0.000222
   D1          0.998222                         0.549517              0.999111    0.983778   0.016222    0.000000
   D2          0.987963                         1.000000              0.991333    0.991333   0.008667    0.000000
   C2          0.996000                         0.560386              0.998000    0.982667   0.017333    0.000000
   D3          0.993296                         0.847770              0.996444    0.983333   0.016667    0.000000

## C2/D3 配對（D3 減 C2：完全記憶下加入不擋聊天；推論單位為人格）

- D3 minus C2 cumulative_return_pct: 平均差 -0.601，95% CI [-1.095, -0.281]，cluster p 0.0133
- D3 minus C2 max_drawdown_pct: 平均差 -0.464，95% CI [-0.832, -0.218]，cluster p 0.0114
- D3 minus C2 risk_annual_pct: 平均差 -1.652，95% CI [-2.955, -0.767]，cluster p 0.0120
- D3 minus C2 trade_induced_pp: 平均差 -0.026，95% CI [-0.047, -0.012]，cluster p 0.0142
- D3 minus C2 filled_orders: 平均差 -0.040，95% CI [-0.160, 0.067]，cluster p 0.5083
- D3 minus C2 turnover_pct: 平均差 -5.008，95% CI [-8.671, -2.675]，cluster p 0.0061
- D3 minus C2 stock_pct: 平均差 0.000，95% CI [0.000, 0.000]，cluster p NA
- D3 minus C2 equity_etf_pct: 平均差 -4.688，95% CI [-8.387, -2.228]，cluster p 0.0105
- D3 minus C2 cash_pct: 平均差 5.142，95% CI [2.796, 8.764]，cluster p 0.0047
- D3 minus C2 Sharpe: 平均差 0.021，95% CI [-0.106, 0.148]，cluster p 0.9064
- D3 minus C2 Delta_RPI: 平均差 -0.000，95% CI [-0.000, -0.000]，cluster p 0.1152

依期間（D3 減 C2）：

period  risk_annual_pct_diff  trade_induced_pp_diff  cumulative_return_pct_diff  drawdown_pct_diff  return_daily_pct_diff  stock_pct_diff  stock_etf_pct_diff  bond_etf_pct_diff  cash_pct_diff  turnover_pct_diff  largest_security_pct_diff  RPI_diff  same_action
 early             -1.701257              -0.075634                   -0.097684          -0.090802              -0.015597             0.0           -4.593150          -0.449262       5.062091          -0.247829                  -5.042412  0.000098     0.990667
  late             -1.551377              -0.000390                   -0.546593          -0.060010              -0.011726             0.0           -4.799717          -0.440770       5.240487          -0.001171                  -5.240487  0.000056     0.998667
middle             -1.702808              -0.000592                   -0.305947          -0.063478              -0.003008             0.0           -4.670208          -0.442515       5.124078          -0.001412                  -5.112722  0.000041     0.998000

## D2/D3 配對（D3 減 D2：記憶方式＋聊天規格＋num_ctx 同時不同）

- D3 minus D2 cumulative_return_pct: 平均差 0.424，95% CI [0.161, 0.871]，cluster p 0.0517
- D3 minus D2 max_drawdown_pct: 平均差 0.308，95% CI [0.115, 0.639]，cluster p 0.0615
- D3 minus D2 risk_annual_pct: 平均差 1.167，95% CI [0.436, 2.360]，cluster p 0.0502
- D3 minus D2 trade_induced_pp: 平均差 0.018，95% CI [0.006, 0.038]，cluster p 0.0585
- D3 minus D2 filled_orders: 平均差 0.480，95% CI [0.307, 0.653]，cluster p 0.0000
- D3 minus D2 turnover_pct: 平均差 3.154，95% CI [1.128, 6.545]，cluster p 0.0573
- D3 minus D2 stock_pct: 平均差 0.000，95% CI [0.000, 0.000]，cluster p NA
- D3 minus D2 equity_etf_pct: 平均差 3.294，95% CI [1.261, 6.733]，cluster p 0.0478
- D3 minus D2 cash_pct: 平均差 -3.317，95% CI [-6.710, -1.305]，cluster p 0.0465
- D3 minus D2 Sharpe: 平均差 0.067，95% CI [-0.054, 0.219]，cluster p 0.2011
- D3 minus D2 Delta_RPI: 平均差 0.000，95% CI [-0.000, 0.000]，cluster p 0.6577

## C/D3 配對

- D3 minus C cumulative_return_pct: 平均差 -0.572，95% CI [-1.074, -0.226]，cluster p 0.0211
- D3 minus C max_drawdown_pct: 平均差 -0.447，95% CI [-0.819, -0.196]，cluster p 0.0155
- D3 minus C risk_annual_pct: 平均差 -1.599，95% CI [-2.930, -0.651]，cluster p 0.0173
- D3 minus C trade_induced_pp: 平均差 -0.026，95% CI [-0.049, -0.010]，cluster p 0.0194
- D3 minus C filled_orders: 平均差 -0.213，95% CI [-0.547, 0.027]，cluster p 0.1806
- D3 minus C turnover_pct: 平均差 -4.898，95% CI [-8.858, -2.084]，cluster p 0.0130
- D3 minus C stock_pct: 平均差 0.000，95% CI [0.000, 0.000]，cluster p NA
- D3 minus C equity_etf_pct: 平均差 -4.543，95% CI [-8.375, -1.903]，cluster p 0.0156
- D3 minus C cash_pct: 平均差 4.719，95% CI [2.164, 8.452]，cluster p 0.0117
- D3 minus C Sharpe: 平均差 -0.029，95% CI [-0.303, 0.215]，cluster p 0.5326
- D3 minus C Delta_RPI: 平均差 -0.000，95% CI [-0.000, 0.000]，cluster p 0.9236

## A/B/C/D1/D2/C2/D3 平均

Group  cumulative_return_pct  max_drawdown_pct  risk_annual_pct  volatility_daily_pct  filled_orders  turnover_pct  cash_pct  stock_pct  equity_etf_pct  bond_etf_pct   Sharpe  trade_induced_pp  Delta_RPI  Sharpe_median
    A               1.177242          1.046260         4.130253              0.205846       2.386667     13.104810 88.118415   3.726401        7.673376      0.468935 0.151163          0.073865   0.000000       1.132748
    B               1.137081          1.280758         4.761081              0.250282       1.040000     13.506797 86.520459   6.604174        6.396196      0.465143 0.028623          0.076617   0.000060       1.150993
    C               1.094053          0.835919         3.062738              0.155662       1.213333      8.941063 91.130933   0.000000        8.669663      0.183708 2.007751          0.049118   0.000022       1.838023
   D1               1.133199          0.851297         3.115614              0.159358       0.973333      8.656848 91.046941   0.000000        8.852960      0.083744 2.177817          0.048011   0.000076       1.838040
   D2               0.098586          0.081429         0.296658              0.014936       0.520000      0.888981 99.166833   0.000000        0.832141      0.000000 1.737475          0.005025   0.000011       1.835460
   C2               1.123390          0.853350         3.115692              0.159210       1.040000      9.051615 90.707480   0.000000        8.814257      0.461540 1.874642          0.048368   0.000059       1.838006
   D3               0.522215          0.389104         1.463878              0.073476       1.000000      4.043379 95.849699   0.000000        4.126565      0.017358 1.890842          0.022829   0.000017       1.835699

## 限制

- 三個 Run 共用同一市場路徑與同一群組；Agent-Day、發言與訊息位置不是獨立樣本。
- 沒有引用不代表沒有影響；與他人行動相同也不代表受到影響。
- D3 的 num_ctx 為 65536，C2 為 32768；兩組 prompt 都遠低於各自上限且皆未截斷，num_ctx 只決定可用空間，但 C2/D3 差異仍包含此設定。
- D3 與 D2 同時在記憶方式（完全記憶 vs FinMem）、聊天規格（不過濾 vs 過濾）與 num_ctx 上不同，D2/D3 差異無法歸因於單一因素。
- D3 沿用舊 D3 的前測（num_ctx 32768），沒有在 65536 下重新前測。
- 多重比較未校正的 p 值僅供探索。
