# D3 組稽核

- 正式：4,500 個唯一 Agent-Day（每 Run 1,500）、450 次反思、4,500 則發言、180 個快照；完整性檢查 ok；記憶檢索、存取、升級紀錄依設計為空。
- prompt 長度：決策最大 32180 tokens，上限 64768（49.7%）；沒有任何截斷或移除。
- 前測：D3 沒有重新做前測，沿用舊 D3 執行（num_ctx 32768）的前測。
  - 依據 configs/pilot_reuse.json 與 configs/formal_freeze.json：{"pilot_reused_from": "<SERVER_HOME>/SinoPac_Financial_Research/experiments/D3_FullMemory_Chat_NoFilter_V4/exec_20261214_11dee14b", "pilot_reuse_reason": "user 2026-12-14: no new pilot; only num_ctx changes (32768 -> 65536) because D3 prompts grew ~450 tokens/day; the source pilot passed (300/300) with identical code", "source_num_ctx": 32768, "num_ctx": 65536, "valid_pilot_days": 300, "posts": 300, "max_prompt_tokens": 7740, "prompt_limit": 32000}
  - 程式在沿用前核對：除 num_ctx 相關設定外，所有凍結檔案與來源執行的凍結雜湊逐一相同，否則拒絕沿用。
- 舊 D3 執行（num_ctx 32768）：每日 prompt 約增加 450 tokens，第 24 日已 13,338，推估第 60 日接近 31,232 上限；依使用者 2026-12-14 決定停止，改以 num_ctx 65536 在本資料夾重新開始。舊資料夾原地保留、未刪除，正式結果不合併。
- 相關資料夾（唯讀計數）：
  - old D3 formal (num_ctx 32768, stopped)：checkpoints 589、反思 50、發言 600（<SERVER_HOME>/SinoPac_Financial_Research/experiments/D3_FullMemory_Chat_NoFilter_V4/exec_20261214_11dee14b/database/D2_V4.sqlite3）
  - old D3 pilot (source of the reused pilot)：checkpoints 300、反思 25、發言 300（<SERVER_HOME>/SinoPac_Financial_Research/experiments/D3_FullMemory_Chat_NoFilter_V4/exec_20261214_11dee14b/tests/pilot_chat/database/D2_V4.sqlite3）
  - D2b formal (5-day FinMem + no-filter chat, stopped)：checkpoints None、反思 None、發言 None（<SERVER_HOME>/SinoPac_Financial_Research/experiments/D2b_FinMem_Chat_NoFilter_V4/exec_20261214_a2fd7db2/database/D2_V4.sqlite3）
  - D2b pilot：checkpoints 130、反思 0、發言 150（<SERVER_HOME>/SinoPac_Financial_Research/experiments/D2b_FinMem_Chat_NoFilter_V4/exec_20261214_a2fd7db2/tests/pilot_chat/database/D2_V4.sqlite3）
- D2b（5 日 FinMem＋不擋聊天）在 2026-12-14 依使用者決定停止並保留；C2 與 D3 取代之。
- workflow.log 標記：
  - PILOT REUSED (no new pilot) <SERVER_HOME>/SinoPac_Financial_Research/experiments/D3_FullMemory_Chat_NoFilter_V4/exec_20261214_11dee14b identical files 17
  - FORMAL COMPLETE {'checkpoints': 4500, 'memory_reflections': 450, 'chat_posts': 4500, 'chat_snapshots': 180, 'chat_messages': 4500, 'chat_exposure': 4500, 'daily_decisions': 4500, 'transactions': 4500, 'long_memory': 8563, 'error_logs': 0}
- 伺服器自 2026-12-05 起 nvidia-smi 因驅動／函式庫版本不符無法使用，僅影響監看；CUDA 運算與本研究的顯示記憶體查詢（直接呼叫 CUDA）正常。GPU 1 上另有非本研究的程式，未停止、未干擾。
- 錯誤紀錄：{}（REJECTED 為拒單，INVALID_* 為格式或引用無效，原始回覆皆保留）。
- 反思補答：0 次反思使用 C 組核准補答規則。

## 發言合規稽核（不過濾，事後以字面規則篩選；非人工審查）

- 4,500 則發言中，命中任一規則 3066 則；核心違規候選（風險分數用語、數字＋分、可能的帳戶金額、帳戶用語＋數字）44 則（0.98%）。
- 若套用 D2 的過濾規則，會被擋下 3057 則（67.9%）；D2 規則可用：True。
- 依規則與字面判讀：

                    rule         literal_reading  hits  posts  share_of_all_posts
       D2_V1_number_unit would_be_filtered_in_D2  4003   3057            0.679333
account_term_with_number                  number    33     33            0.007333
            money_amount possible_account_amount    13     13            0.002889
            money_amount             price_level   254    248            0.055111

- 逐則命中與原文見 D3組發言內容.xlsx（compliance_core_hits、compliance_all_hits）。規則只看字面，價位與成交量等市場數字可能被誤判，需以原文判讀。
- 凍結檔案雜湊見 configs/formal_freeze.json；群組名單雜湊見 chat_SHA256SUMS.txt。
