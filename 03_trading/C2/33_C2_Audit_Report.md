# C2 組稽核

- 正式：4,500 個唯一 Agent-Day（每 Run 1,500）、450 次反思；聊天表全部為 0；完整性檢查 ok；記憶檢索、存取、升級紀錄依設計為空。
- prompt 長度：最大 16311 tokens，上限 32000（51.0%），沒有任何截斷或移除。
- 前測（獨立資料庫，25 人 × 12 日）：{"valid_pilot_days": 300, "reflections": 25, "max_prompt_tokens": 4168, "prompt_limit": 32000, "idempotent_counts": {"chat_exposure": 0, "chat_messages": 0, "chat_posts": 0, "chat_snapshots": 0, "checkpoints": 300, "daily_decisions": 300, "error_logs": 0, "long_memory": 325, "memory_reflections": 25, "transactions": 300}}。
- 前測紀錄（皆保留於 tests/）：
  - pilot_chat_attempt1_20261214T142606：已寫入 25 個 Agent-Day、0 次反思。關閉聊天時，每日結束的進度列印對空的快照雜湊取前 12 字（TypeError: NoneType），程式在列印處停止。只修正列印並新增回歸測試；為讓 C2 與 D3 程式完全相同，兩組前測都重新執行，舊前測原地保留。決策邏輯未變。
  - tests/pilot_chat：最終前測，通過後才開始正式實驗。
- 其他紀錄：D2b（不擋聊天、5 日記憶）在 2026-12-14 14:13 依使用者決定停止並保留；C2 與 D3 取代之。
- GPU 1 上另有約 17 GB 非本研究的程式佔用，未停止、未干擾；C2 完成後該佔用亦已釋放。伺服器自 2026-12-05 起 nvidia-smi 因驅動／函式庫版本不符無法使用，僅影響監看，CUDA 運算與本研究的顯示記憶體查詢（直接呼叫 CUDA）正常。
- 錯誤紀錄：{}（REJECTED 為拒單，INVALID_* 為格式或引用無效，原始回覆皆保留）。
- 反思補答：0 次反思使用 C 組核准補答規則。
- 凍結檔案雜湊見 configs/formal_freeze.json。
