# 新版 A 組 No-Memory 研究成果移轉紀錄

版本 `A_20261205_v01`。實驗 ID 為 `ETFMEM_V2_A_NOMEMORY_QWEN38_Q8`。正式交易紀錄來自 Windows 的 `alpha.research_sim_v2`。來源資料庫快照時間為 2026-12-05 12:25:00.309816 +08:00，交易使用 REPEATABLE READ READ ONLY。原始檔案位於 `<LOCAL_HOME>\Documents\Codex\2026-12-02\files-mentioned-by-the-user-pdf\outputs\research_outputs\ETFMEM_V2_A_NOMEMORY_QWEN38_Q8`。

## 研究範圍與完成筆數

R1、R2、R3 的種子依序為 37、38、39。逐一比對 25 位 Agent、60 個決策日及三個正式 Run 的共同鍵，每個 Run 均有 1,500 筆。決策日為 2026-07-17 至 2026-10-13，最後成交及評價日為 2026-10-14。4,500 筆指令中，買入 189、賣出 0、持有 4,311。179 筆成交，其中 133 筆含零股；另有 10 筆因現金不足拒單。每筆交易狀態都對應一筆每日帳戶及原始指令。

| PostgreSQL 表 | 正式匯出筆數 |
|---|---:|
| experiment_config | 1 |
| experiment_agents | 25 |
| market_snapshot_manifest | 1 |
| simulation_runs | 3 |
| daily_decisions | 4,500 |
| transactions | 4,500 |
| portfolio_daily | 4,500 |
| error_logs | 10 |

## 備份與還原驗證

八表在同一來源快照內依實驗 ID 篩選。含 Run 的五張表另限 R1、R2、R3。原始先導的三對請求及回覆放在 `archive/A01_pilot`，問卷證據放在 `shared/questionnaires`。交易資料庫備份只含本實驗正式資料。

在 Windows 獨立的 PostgreSQL 19 暫存叢集載入篩選資料，逐項核對來源欄位、型別、預設值、限制與索引，再用 pg_dump 產生 custom format 備份及 schema SQL。已在同一暫存叢集的第二個空白資料庫用 pg_restore 完整還原，逐表核對所有欄位文字表示與每一列的出現次數。驗證紀錄與目錄清單在 `experiments/A_NoMemory/database_backup`。

## 人格、行情與模型

交易模型使用每位 Agent 的固定人物財務背景及風險特質 JSON。25 份人格與資料庫中的 profile 逐一相等。V3 雙問卷的評估對象為當時凍結的問卷全文。交易用雙表組合的問卷狀態另見方法學。股票與 ETF 未調整價格、資料來源、交易日期與配息快照在 `shared/market_snapshot`。模型為 `qwen3.8:27b-q8_0`，digest 為 `8f5fb6b71ea00052cbe8545738c55ce61112c4e571cb60ca4dad00b131766039`。模型參數、零股、滑價及費稅設定保存在 `shared/configs`。原始控制程式含當時的 Windows 路徑，封存副本供稽核與重建使用。

## 檔案完整性與交收

目的地為 `<SERVER_HOME>/SinoPac_Financial_Research/A_20261205_v01`。上傳前確認 SSH 個人目錄可寫，NFS 掛載顯示約 129 TiB 可用，此為檔案系統可用空間。使用已登入的 MobaXterm SFTP 分段傳輸。分段的大小與 SHA-256 均由 Windows 產生，接收器會指明需要重傳的分段，重試時可沿用已通過的檔案。

`A_Group_File_Manifest.csv` 列出研究檔案、位元組數及 SHA-256。`A_Group_SHA256SUMS.txt` 另外涵蓋檔案清單本身。兩個清單及檔案數再由傳輸 ZIP 的 SHA-256 一併驗證，避免循環雜湊。來源原生日誌為逐筆 JSON，沒有 JSONL／NDJSON。每個正式 Run 的原始請求與回覆各有 1,500 個檔案。

Ubuntu 完成分段、整包、逐檔雜湊、ZIP CRC、CSV、JSON、Excel 容器及逐筆原始回覆核對後，才在版本根目錄簽出 `A_Group_Server_Verification.json`。該檔由接收端產生，另計於傳輸後的檔案數。可從中取得實際交收時間、檔案數、位元組數、整包 SHA-256 與資料解析筆數。Ubuntu 的預設埠、標準路徑及 PATH 查核未顯示可用 PostgreSQL 服務或工具。本次使用 Windows 暫存庫執行實際還原。

## 後續比較與還原

在版本根目錄直接讀取 `experiments/A_NoMemory/csv/05_A_Daily_Decisions.csv`、`06_A_Transactions.csv`、`07_A_Daily_Portfolio.csv`。三表依 Run、Agent ID、決策序號銜接。原欄位資料位於同目錄的 `A_group_*.csv`，其中代號應讀成字串，`day_index` 從 0 開始。比較交易行為請使用決策 action，比較實際交易請篩選 execution.status 為 FILLED。B、C、D 目錄保留空白。可比較相同 Agent、交易日、市場快照與種子的結果，各組記憶與帳戶須獨立初始化。

如日後取得資料庫授權，可在另行核准的新空白研究資料庫，用相容的 PostgreSQL 19 工具執行 `pg_restore --exit-on-error --single-transaction --no-owner --no-privileges -d <新空白資料庫> A_group_results.dump`，再與上表筆數及 `restore_verification.json` 比對。

