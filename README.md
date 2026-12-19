# 記憶會讓 AI 投資人更像真人嗎？——重現資料包

以大型語言模型代理人模擬台灣 ETF 交易，並以行為金融情境實驗驗證。本 repo 是「前瞻金融研究競賽」研究報告的分析結果重現資料包（Replication Package），收錄人格設定、問卷校正紀錄、四組交易模擬（A、B、C2、D3）與延伸組 D3H的程式與完整紀錄、行為金融情境實驗的題目與原始回應，以及報告的圖表與產生程式。

> 本研究的所有投資人都是合成代理人，不含任何真實投資人或客戶資料；研究結論僅適用於本研究的 25 位合成代理人、所用模型與這段 60 個交易日的市場資料。

## 研究設計摘要

| 項目 | 內容 |
|---|---|
| 合成投資人 | 25 位（5 個年齡群 × 5 個風險等級 PR1–PR5），17 項人物與財務背景＋8 項風險控制值 |
| 人格驗證 | Grable & Lytton 13 題風險容忍量表迭代校正（25 位三次皆符合目標等級），凱基投信 KYC 交叉驗證 |
| 模型 | `qwen3.8:27b-q8_0`（Ollama 本地部署）；交易 temperature 0.2，問卷 0.4 |
| 交易模擬 | 60 個交易日（2026-07-17 起，14 檔標的）× 25 人 × 3 Run ＝ 每組 4,500 個代理人－交易日，四組共 18,000 |
| 四組設計 | A 無記憶；B 五日記憶＋三項動態風險值；C2 完全記憶＋每 10 日反思；D3 = C2＋25 人群組聊天 |
| 延伸組 D3H | D3＋發言與決策都看得到 14 檔標的最近 60 個交易日的開高低收量；與 D3 R1 同種子，1 個 Run（1,500 個代理人－交易日） |
| 情境實驗 | 六類行為偏誤題組（損失趨避、處分效果、定錨、框架、心理帳戶、損益兩平／賭場金錢），主實驗 7,650 次＋補充實驗 1,350 次，共 9,000 次推理；D3H 另 625 次 |

## 目錄結構

```
01_personas/                    25 位合成人格（交易用結構化欄位、問卷凍結人格全文）
02_questionnaire_validation/    G&L 迭代校正與 KYC 交叉驗證（V2、V2 續、V3；正式採用 V3）
03_trading/
  A/                            A 組：無記憶（含共用的人格、問卷、市場資料快照與交易引擎原始碼 shared/）
  B/                            B 組：五日記憶＋動態風險（含 β 校準 calibration.zip、資料庫 B_V4.sqlite3.zip）
  C2/                           C2 組：完全記憶＋階段反思
  D3/                           D3 組：完全記憶＋群組聊天（含 38–43 號聊天紀錄）
  D3H/                          延伸組 D3H：D3＋近三個月歷史行情（history.py、history_bars.json、build_history.py；results/ 為與 D3 R1 的配對比較）
04_behavioral_experiments/
  main/                         主實驗：題目 scenarios/、程式 scripts/、第 60 日狀態 states/、原始回應、分析與圖表
  supplement_S2/                補充實驗 S2：E06 損益兩平／賭場金錢五組、E04 框架 B／C2／D3
  supplement_D3H/               D3H 第 60 日狀態的情境實驗（625 題，題目、選項順序與種子同 D3 R1；analysis/ 為與 D3 的比較）
05_report/                      研究報告正文 PDF（完整版與 12 頁濃縮版）、報告圖表與產生程式（build/content.py 完整版、content_short.py 濃縮版；build/d3h_stats/ 為 D3H 補充數字的計算程式）
SHA256SUMS.txt                  本 repo 所有檔案的 SHA256 核對清單
```

各組檔案以編號命名（編號依組別略有不同），例如 B 組的 `11_Daily_Decisions.csv`（每日決策）、`12_Transactions.csv`（成交）、`13_Daily_Portfolio.csv`（每日帳戶）、`07_Daily_Dynamic_Risk_Profiles.csv`／`08_Daily_RPI.csv`（三項動態風險值與 RPI）；C2、D3 對應為 15–17 號檔。B、C2、D3 均附 `*_Methodology.md`（方法）與 `*_Audit_Report.md`（稽核），C2、D3 另附 `*_Data_Dictionary.xlsx`（欄位說明）；A 組的方法與報告在 `A/experiments/A_NoMemory/reports/`。

## 報告章節與檔案對照

| 報告章節 | 對應檔案 |
|---|---|
| 2.1 合成投資人與問卷迭代驗證（圖 1、表 1） | `01_personas/`、`02_questionnaire_validation/Questionnaire_Validation_V3/`、`05_report/build/figs_persona_v3.py` |
| 2.2 交易模擬設計（表 2） | `03_trading/A/shared/source_code/`、各組 `*_Experiment_Config.json` |
| 2.3 三項動態風險值與 RPI（式 1–3） | `03_trading/B/calibration.zip`、`03_trading/B/06_Risk_Coefficients_V4.json`、各組 `07_*`、`08_Daily_RPI.csv`、`analyze_rpi.py` |
| 2.4 情境實驗與題目（表 3） | `04_behavioral_experiments/*/scenarios/`、`scripts/` |
| 3.1–3.3 交易結果（圖 2、圖 3、表 4） | 各組每日決策、成交與帳戶檔；`05_report/build/make_figs.py`；D3H 的表 4 欄位、理由重複、持股日盈虧與群組聊天數字：`05_report/build/d3h_stats/` |
| 3.4 情境實驗結果（圖 4、表 5–7） | `04_behavioral_experiments/*/analysis/`、`reports/`、`figures/` |
| 2.6、3.6 延伸實驗 D3H（圖 5、表 8–9） | `03_trading/D3H/`（`results/D3H_vs_D3_R1配對比較.xlsx`、`results/analyze_d3h.py`）、`04_behavioral_experiments/supplement_D3H/analysis/` |

## 解壓縮

為符合 GitHub 單檔 100MB 的限制並減少檔案數量，下列項目以 zip 壓縮（解壓後即為原始檔或原始資料夾）：

- `03_trading/A/experiments/A_NoMemory/raw_prompts.zip`、`raw_responses.zip`：A 組每個代理人－交易日的完整提示與模型回應
- `03_trading/B/raw_prompts.zip`、`raw_responses.zip`、`calibration.zip`：B 組完整提示、回應與 β 校準紀錄
- `03_trading/B/database/B_V4.sqlite3.zip`：B 組 SQLite 資料庫
- `03_trading/C2/15_Daily_Decisions.csv.zip`、`03_trading/D3/15_Daily_Decisions.csv.zip`：含完整提示與回應的每日決策
- `03_trading/D3H/raw_prompts.zip`、`raw_responses.zip`、`raw_chat.zip`、`raw_reflections.zip`、`database/D2_V4.sqlite3.zip`：D3H 完整提示、回應、發言、反思與 SQLite 資料庫
- `04_behavioral_experiments/supplement_D3H/raw_results/02_Raw_Responses_D3H.jsonl.zip`：D3H 情境實驗原始回應
- `04_behavioral_experiments/main/raw_results/02_Raw_Responses.jsonl.zip`、`supplement_S2/raw_results/02_Raw_Responses_S2.jsonl.zip`：情境實驗全部原始回應

在 repo 根目錄可用以下指令核對檔案完整性：

```bash
sha256sum -c SHA256SUMS.txt
```

## 隱私處理說明

公開前已移除研究伺服器位址、帳號與個人電腦路徑：文字檔、xlsx 與 SQLite 資料庫中的這些字串分別替換為 `<SERVER_IP>`、`<SERVER_USER>`、`<SERVER_HOME>`、`<SERVER_NFS>` 與 `<LOCAL_HOME>`，其餘內容未更動。因此各組資料夾內原有的 `*_SHA256SUMS.txt`／`*_File_Manifest.csv`，對含有上述路徑的少數檔案以及改為 zip 的項目不再相符；請以根目錄的 `SHA256SUMS.txt` 核對本 repo 的檔案。

## 重新執行的條件

- 交易與情境實驗需以 Ollama 部署同一模型（`qwen3.8:27b-q8_0`，digest 記錄於各組 config），並具備可容納 32K–80K 上下文的 GPU；程式中的路徑需依自身環境替換上述佔位字串。
- 各組的套件版本見 `requirements*.txt`／`*.lock.txt` 與 `environment*.json`。
- 即使使用相同種子，不同硬體、驅動或服務版本仍可能產生細微差異；本 repo 保存的原始回應即為報告使用的正式結果，所有統計可直接由這些紀錄重算，不需重新呼叫模型。

## 推論單位

所有推論以 25 位代理人為單位：3 個 Run 或 3 次重測先在代理人內平均，4,500 個代理人－交易日不視為獨立樣本；同一族檢定以 Holm（1979）法校正多重比較。
