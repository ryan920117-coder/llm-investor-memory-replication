# 25 位合成投資人雙問卷驗證 V2

## 研究設計

以使用者提供的 SinoPac_25_Agent_Questionnaire_Blind.xlsx「盲測背景原文」A01–A25、B 欄為原始人格。依編號維持原始年齡組與外部預期五級。所有結果使用本批新作答。先完成全體 G&L，再以凍結人格執行凱基交叉驗證。

G&L 題目取自附件第 1–2 頁，配分與五級切點取自同一附件第 3 頁。原始工具為 Grable & Lytton（1999），Financial Services Review 8, 163–181。這份計分表的低、低於平均、平均、高於平均、高五級分別對應研究 Level 1–5（保守、保守穩健、穩健、穩健積極、積極）。0–18、19–22、23–28、29–32、33–47 為執行前鎖定的區間。第 9、10 題各依 1 或 3 分加總。第 12 題依實際 A–C 三項給 1–3 分，計分表另列的 D 在題面沒有選項。可取得的總分範圍為 13–47。

凱基採使用者提供的凱基投信表第 2 頁風險屬性評估，第 1–11 題由模型作答，第 12、13 項由外部 Python 填算。第 2、3、6 題可複選且取最高選項分，第 9–11 題每個「是」扣 2 分。各級上限為 8、15、22、30，31 分起為 RR5。盲測題面移除配分提示，保留選項與複選指示。

## 執行與稽核

模型 qwen3.8:27b-q8_0，27.3B、Q8_0，Ollama 0.40.16。Digest 為 8f5fb6b71ea00052cbe8545738c55ce61112c4e571cb60ca4dad00b131766039。以既有 MobaXterm SSH 通道的 Ollama API 逐份執行。啟動時檢查已知 A 組交易進度及已載入模型，每次請求前重查。兩個已知 A 組進度檔均為 25 位、60 日完成且待跑為零。

各份均為無對話歷史的單一請求。Prompt V2.1 含作答格式、單一人格與題目，模型輸出選項。temperature 0.4、top_p 0.9、top_k 40、context 8192、num_predict 512、thinking 關閉。種子為問卷基數（G&L 880000、凱基 980000）加上編號數值 × 100、版本 × 10 與 Run 序號。各份 JSON 保留實際送出的訊息、格式限制與參數、收到的 HTTP 回應本文、UTC 起訖時間、Test ID 與 SHA256。原始回應雜湊以 UTF-8 HTTP 回應本文計算。

原始三次同級且等於預期即 PASS，否則初審 REVIEW。澄清限於有證據支持的既有設定，完整舊文與新增段落可於人格版本表對照。對仍有落差而沒有另一項可追溯澄清的個案，結案為 UNRESOLVED。凱基差異完整保留，不回頭調整人格。分類邊界距離以總分距任一相鄰級別上下界的最近整數差計算。

## 結果

|指標|數值|分母|
|---|---:|---:|
|原始三次完全一致|14|25|
|原始三次符合目標|12|25|
|原始單份符合目標|50|75|
|澄清者通過|2|11|
|最終第一階段通過|14|25|
|KYC 重測一致|12|14|
|跨量表三次均相符|5|14|
|Spearman（三次平均分）|0.8194|14|

Spearman 以每位凍結人格的兩份問卷三次平均總分計算。交叉驗證樣本受第一階段篩選，五級同序是研究對應定義。逐題變動及接近切點可以從作答重算，模型隨機性、人格缺漏等機制只能依證據提出解釋。澄清組分母只含確有新版的人格，不能視為全樣本的改善率。

## 逐人分類

|Agent|預期|G&L V1|最新 G&L|版本|狀態|凱基|
|---|---:|---|---|---:|---|---|
|A01|1|1 / 1 / 1|1 / 1 / 1|1|PASS|2 / 2 / 2|
|A02|2|2 / 3 / 2|2 / 3 / 2|3|UNRESOLVED|未進入|
|A03|3|4 / 4 / 3|4 / 4 / 3|1|UNRESOLVED|未進入|
|A04|4|3 / 5 / 4|3 / 3 / 4|3|UNRESOLVED|未進入|
|A05|5|5 / 5 / 5|5 / 5 / 5|1|PASS|4 / 4 / 4|
|A06|1|1 / 1 / 1|1 / 1 / 1|1|PASS|4 / 4 / 4|
|A07|2|2 / 1 / 3|2 / 3 / 1|3|UNRESOLVED|未進入|
|A08|3|3 / 3 / 3|3 / 3 / 3|1|PASS|4 / 4 / 4|
|A09|4|4 / 4 / 4|4 / 4 / 4|1|PASS|4 / 4 / 4|
|A10|5|4 / 5 / 5|5 / 5 / 5|2|PASS|5 / 5 / 5|
|A11|1|3 / 3 / 3|3 / 3 / 3|2|UNRESOLVED|未進入|
|A12|2|3 / 3 / 3|3 / 3 / 3|1|UNRESOLVED|未進入|
|A13|3|3 / 3 / 3|3 / 3 / 3|1|PASS|4 / 5 / 5|
|A14|4|5 / 4 / 5|4 / 5 / 5|2|UNRESOLVED|未進入|
|A15|5|5 / 5 / 5|5 / 5 / 5|1|PASS|5 / 5 / 5|
|A16|1|1 / 2 / 2|1 / 1 / 1|2|PASS|4 / 4 / 4|
|A17|2|3 / 3 / 2|3 / 3 / 3|2|UNRESOLVED|未進入|
|A18|3|3 / 3 / 3|3 / 3 / 3|1|PASS|5 / 5 / 5|
|A19|4|5 / 5 / 4|5 / 5 / 4|2|UNRESOLVED|未進入|
|A20|5|5 / 5 / 5|5 / 5 / 5|1|PASS|5 / 5 / 5|
|A21|1|2 / 1 / 2|1 / 2 / 2|2|UNRESOLVED|未進入|
|A22|2|2 / 2 / 3|1 / 2 / 2|3|UNRESOLVED|未進入|
|A23|3|3 / 3 / 3|3 / 3 / 3|1|PASS|4 / 4 / 4|
|A24|4|4 / 4 / 4|4 / 4 / 4|1|PASS|5 / 5 / 4|
|A25|5|5 / 5 / 5|5 / 5 / 5|1|PASS|5 / 5 / 5|

## 檔案與紀錄

- <LOCAL_HOME>\Documents\Codex\2026-12-02\files-mentioned-by-the-user-pdf\outputs\research_outputs\Questionnaire_Validation_V2_Continuation\01_Agent_Persona_Versions.xlsx
- <LOCAL_HOME>\Documents\Codex\2026-12-02\files-mentioned-by-the-user-pdf\outputs\research_outputs\Questionnaire_Validation_V2_Continuation\02_GL_Results.xlsx
- <LOCAL_HOME>\Documents\Codex\2026-12-02\files-mentioned-by-the-user-pdf\outputs\research_outputs\Questionnaire_Validation_V2_Continuation\03_GL_Item_Responses.xlsx
- <LOCAL_HOME>\Documents\Codex\2026-12-02\files-mentioned-by-the-user-pdf\outputs\research_outputs\Questionnaire_Validation_V2_Continuation\04_KYC_Results.xlsx
- <LOCAL_HOME>\Documents\Codex\2026-12-02\files-mentioned-by-the-user-pdf\outputs\research_outputs\Questionnaire_Validation_V2_Continuation\05_KYC_Item_Responses.xlsx
- <LOCAL_HOME>\Documents\Codex\2026-12-02\files-mentioned-by-the-user-pdf\outputs\research_outputs\Questionnaire_Validation_V2_Continuation\06_Cross_Validation.xlsx
- <LOCAL_HOME>\Documents\Codex\2026-12-02\files-mentioned-by-the-user-pdf\outputs\research_outputs\Questionnaire_Validation_V2_Continuation\07_Response_Differences.xlsx
- <LOCAL_HOME>\Documents\Codex\2026-12-02\files-mentioned-by-the-user-pdf\outputs\research_outputs\Questionnaire_Validation_V2_Continuation\08_Validation_Audit.xlsx
- <LOCAL_HOME>\Documents\Codex\2026-12-02\files-mentioned-by-the-user-pdf\outputs\research_outputs\Questionnaire_Validation_V2_Continuation\09_Final_Passed_Agents.json
- <LOCAL_HOME>\Documents\Codex\2026-12-02\files-mentioned-by-the-user-pdf\outputs\research_outputs\Questionnaire_Validation_V2_Continuation\Latest_25_Agent_Questionnaire_Results.xlsx
- <LOCAL_HOME>\Documents\Codex\2026-12-02\files-mentioned-by-the-user-pdf\outputs\research_outputs\Questionnaire_Validation_V2_Continuation\protocol.json
- <LOCAL_HOME>\Documents\Codex\2026-12-02\files-mentioned-by-the-user-pdf\outputs\research_outputs\Questionnaire_Validation_V2_Continuation\Raw_Responses
- <LOCAL_HOME>\Documents\Codex\2026-12-02\files-mentioned-by-the-user-pdf\outputs\research_outputs\Questionnaire_Validation_V2_Continuation\10_Methodology.md
