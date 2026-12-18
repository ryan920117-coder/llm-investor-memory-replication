# RPI 追加分析稽核

目標實驗 ETFMEM_V4_B_PARTIAL_MULTIDIM_RPI_QWEN38_Q8。A 組有 4500 筆可驗證帳戶紀錄，缺少曝險估值 0 筆。V4 收到 4500 筆每日三維紀錄與 4500 筆帳戶紀錄。完整性狀態為 Complete。各表的 NA 表示資料不足，不能解讀為穩定。處理前後已比對封存輸入雜湊，資料庫採 mode=ro、query_only 及一致讀取交易。實際輸入雜湊見 audit.json。
