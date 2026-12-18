# C2 組方法學（完全記憶，無聊天）

- 實驗 ETFMEM_V4_C2_FULLMEMORY_MULTIDIM_RPI_QWEN38_Q8；執行 exec_20261214_2f203790；C 組參照 exec_20261209_8097e63a（結果保留，未修改）。
- 與 C 組相同：25 位 Persona、市場快照、標的池、60 個交易日、初始帳戶、零股、成交價、費稅、模型 qwen3.8:27b-q8_0、溫度、三個 Run 的 seed、10 日反思週期與反思規則、動態風險係數與 RPI（仍只用最近 5 日）。詳見 03_CC2_Compatibility_Report.xlsx。
- 處理差異（使用者 2026-12-14 決定「C 組想做完全記憶，每次實驗都記所有天數」）：
  - 決策 prompt 的「過去所有交易日的個人經驗」列出本 Run 第 1 日到前一日的每一個交易日紀錄（C 組的 5 日紀錄格式＋拒單原因與帳戶收盤價值），不刪減。
  - 「全部階段反思（長期記憶）」列出所有已可用的 10 日反思；不做 FinMem 檢索排序、衰減或升級。
  - 不截斷：prompt 若超過上限即停止並寫入 reports/context_incompatible.json；正式實驗未發生。
  - 沒有群組聊天：不發言、不建快照、prompt 中沒有聊天區塊、輸出沒有 used_chat_message_ids。
- 推論參數：num_ctx 32768、num_predict 768（C 為 4096／384）。凍結解析器的總長檢查依 num_ctx 套用；可用 prompt 上限 32000 tokens。
- 硬體：GPU 1 NVIDIA RTX A6000（Ollama 端點 11538），與 D3（GPU 0）同時執行；兩組程式相同，只有 configs/group.json 不同。
- 推論單位為 25 位人格；三個 Run 為重複測量；4,500 個 Agent-Day 不是獨立樣本。
