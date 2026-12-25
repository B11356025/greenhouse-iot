# 溫網室環境監測與自動噴霧降溫系統

物聯網基礎與實作｜期末實務專題（115-1）

溫網室太熱、太乾時，系統自動開啟霧化器噴霧；土壤缺水時主動提醒；管理者可透過 Node-RED 儀表板遠端監控、切換手動模式，所有資料寫入 CSV 檔。

![系統架構](docs/architecture.png)

## 系統流程

感測 → 判斷 → 控制 → 上傳

1. **感測**：Pico W 每 2 秒讀取 DHT11 溫濕度與土壤濕度。
2. **判斷**：在裝置本地比對開、關兩組門檻，網路中斷時仍能控制。
3. **控制**：繼電器開關霧化器，OLED 顯示數值與觸發原因。
4. **上傳**：每 5 秒以 MQTT 上傳到 Node-RED；開關事件發生時立即上傳。

## 控制規則

| 規則 | 觸發條件 | 動作 |
|---|---|---|
| 開始噴霧 | 溫度 ≥ 30°C **或** 濕度 ≤ 60% | 繼電器開啟霧化器 |
| 停止噴霧 | 溫度 ≤ 28°C **且** 濕度 ≥ 70% | 繼電器關閉霧化器 |
| 澆水提醒 | 土壤濕度 < 30% | 發出通知 |
| 感測異常 | 讀不到溫濕度 | 關閉霧化器 |
| 手動模式 | 儀表板選「手動開／手動關」 | 依指令開關 |

開、關門檻分開形成緩衝區間，避免霧化器在門檻附近反覆開關。

## 硬體與接線

| 元件 | Pico W 腳位 | 供電 |
|---|---|---|
| DHT11 DATA | GP15 | 3V3 |
| 土壤濕度 SIG | GP26（ADC0） | 3V3 |
| OLED SDA／SCL | GP4／GP5 | 3V3 |
| 繼電器 IN | GP16 | VBUS（5V） |

| Wokwi 模擬 | 實體成品 |
|---|---|
| ![Wokwi 接線圖](docs/wokwi_wiring.png) | ![實體麵包板](docs/real_board.jpg) |

Wokwi 模擬專案：https://wokwi.com/projects/483847823854749697

## 檔案說明

| 資料夾 | 內容 |
|---|---|
| `pico/` | 實體 Pico W 用的程式：`main.py`、`ssd1306.py`（OLED 驅動）、`umqtt_simple.py`（MQTT 用戶端） |
| `wokwi/` | Wokwi 模擬用的 `diagram.json` 與程式（使用 DHT22、Wokwi-GUEST Wi-Fi） |
| `node-red/` | Node-RED 流程 `flow_greenhouse.json`（需安裝 `node-red-dashboard`） |
| `data/` | 實體連續運作紀錄 `greenhouse_log.csv` |
| `docs/` | 架構圖、接線圖、實測曲線等圖片 |

## 使用方式

**Pico W**

1. 用 Thonny 燒錄 MicroPython（Raspberry Pi Pico W）。
2. 修改 `pico/main.py` 開頭的 `WIFI_SSID`、`WIFI_PASS`（只能用 2.4GHz）。
3. 把 `pico/` 裡的三個檔案存進 Pico W，`main.py` 會在開機時自動執行。

**Node-RED**

1. 安裝 Node.js 與 Node-RED：`npm install -g --unsafe-perm node-red`
2. 在節點管理安裝 `node-red-dashboard`。
3. 匯入 `node-red/flow_greenhouse.json` 並部署，打開 `http://127.0.0.1:1880/ui` 即為儀表板。

## 實測結果

12/25 實體連續運作 47 分鐘，共記錄 486 筆資料：

- 自動開啟、自動關閉霧化器各 2 次（手握 DHT11 升溫至 30°C 觸發）
- 遠端手動控制 3 次，繼電器皆正確動作
- 緩衝區間實例：14:02:54 溫度已降到 28°C，但濕度只有 61%，霧化器持續運作到 14:04:58 濕度回到 70% 才關閉

![連續運作曲線](docs/run_chart.png)

## 已知問題

- **土壤濕度未完成實測**：Grove 接頭孔距 2.0mm，杜邦線為 2.54mm，無法穩定接觸。建議改用針腳版感測器或 Grove 轉杜邦線。
- **霧化器未與繼電器連接**：霧化器需 5V／1A，且模組沒有接線端子，需焊接電源線；目前以繼電器動作代表開關，噴霧另以充電器供電展示。
- **使用 HiveMQ 公用 Broker**：任何人都能訂閱與發佈，實際部署應改用自架 Broker 並設定帳號密碼。

## 授權

`ssd1306.py` 與 `umqtt_simple.py` 改寫自 [micropython-lib](https://github.com/micropython/micropython-lib)（MIT License）。
