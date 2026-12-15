# etf-daily

每個美股交易日自動產生 4 張橫式圖，給 LINE 官方帳號推播：

1. 全球指數　2. 類股板塊　3. 避險／風險偏好　4. 關鍵比值

- `scripts/make_charts.py`：用 yfinance 抓資料、畫圖（日K＋SMA20/55/200）、更新 `line_body.json`
- `.github/workflows/daily.yml`：台灣時間週二～週六 06:30 自動執行；在 Actions 頁面按「Run workflow」可手動執行
- `line_body.json`：GitHub 直接 POST 給 LINE broadcast 的內容（4 張圖，無文字），需要 repo secret `LINE_CHANNEL_TOKEN`
- 圖檔名含台灣日期，舊圖保留 30 天
