# D3 組執行結果

ETFMEM_V4_D3_FULLMEMORY_CHAT_NOFILTER_MULTIDIM_RPI_QWEN38_Q8

exec_20261214_859ef56f

<SERVER_HOME>/SinoPac_Financial_Research/experiments/D3_FullMemory_Chat_NoFilter_V4/exec_20261214_859ef56f

各 Run 起訖（UTC）

run_id                              min                              max
    R1 2026-12-14T12:56:54.386076+00:00 2026-12-15T04:41:16.975784+00:00
    R2 2026-12-15T04:44:00.989782+00:00 2026-12-15T19:33:46.683946+00:00
    R3 2026-12-15T19:35:42.521173+00:00 2026-12-16T09:51:15.438079+00:00

run_id  action
R1      BUY         25
        HOLD      1475
R2      BUY         22
        HOLD      1478
R3      BUY         28
        HOLD      1472

prompt tokens

                        scope    n         mean     p50      p99   max  limit  max_share
              D3 decision all 4500 13702.529333 13296.0 27357.30 32180  64768   0.496850
               D3 decision R1 1500 14572.669333 14178.5 28970.88 32180  64768   0.496850
               D3 decision R2 1500 13348.138667 12877.0 26752.30 28620  64768   0.441885
               D3 decision R3 1500 13186.780000 12885.0 26089.88 27821  64768   0.429549
C2 decision all (limit 32000) 4500  8160.856000  8066.5 15460.05 16311  64768   0.251837
                  D3 post all 4500 11937.353333 11540.0 25572.03 30393  64768   0.469260
