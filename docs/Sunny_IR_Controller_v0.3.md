# Sunny IR Controller — 開發紀錄 v0.3

**紀錄日期：** 2026-12-16  
**目前發射程式：** Sunny IR Transmitter v0.3  
**接收測試工具：** Sunny IR Recorder v0.1  
**開發平台：** ESP32-S3-N16R8 / Arduino IDE  
**項目狀態：** 電燈三項控制功能已完成程式整合，其中兩項已通過實物測試，分段色溫待驗證。

## 1. 項目目標與範圍

使用 ESP32 接收、解碼及重現房間電燈遙控器的紅外線信號，取代日常使用的三項實體遙控器功能，並為後續 Wi-Fi 遙控及網頁介面提供可重用的紅外線控制基礎。

目前範圍只包括電燈的開關、小夜燈及分段色溫。其餘五個原遙控器按鍵不納入本版操作選單；Panasonic 冷氣、Wi-Fi、HTTP API、網頁介面及智能家居整合均不屬於本版已完成的功能。

## 2. 目前功能與驗證狀態

| Serial 指令 | 功能     | 原遙控器按鍵 | NEC Command | 實作狀態 | 實物驗證                   |
|-------------|----------|--------------|-------------|----------|----------------------------|
| `1`         | 電燈開關 | 1            | `0x01`      | 已整合   | 成功                       |
| `2`         | 小夜燈   | 8            | `0x05`      | 已整合   | 成功（先前 v0.2 使用 `8`） |
| `3`         | 分段色溫 | 7            | `0x06`      | 已整合   | 待測試                     |

- 開關燈：以相同 NEC 指令切換電燈開關狀態（Toggle）。ESP32 並未讀取電燈實際狀態。
- 小夜燈：已成功發射並控制小夜燈；重複按下時的完整狀態轉換尚未記錄。
- 分段色溫：已從原遙控器紀錄確認指令，並加入 v0.3；實際可切換的色溫種類、順序及循環行為尚待測試。
- v0.3 將小夜燈輸入由 `8` 改為 `2`，紅外線指令本身不變。

## 3. 硬件及開發環境

| 項目           | 配置                                      |
|----------------|-------------------------------------------|
| 主控開發板     | ESP32-S3-N16R8（16 MB Flash、8 MB PSRAM） |
| IR 接收模組    | 38 kHz 解調接收模組，3.3 V 供電           |
| IR 發射模組    | 940 nm 紅外線發射模組，5 V 供電           |
| 電平轉換模組   | TXS0108E，8 通道，3.3 V / 5 V             |
| 接收 GPIO      | GPIO 4                                    |
| 發射 GPIO      | GPIO 5                                    |
| 開發工具       | Arduino IDE                               |
| 函式庫         | Arduino-IRremote 4.x（確切小版本未記錄）  |
| Serial Monitor | 115200 baud                               |
| 目標控制距離   | 約 1 m（最遠有效距離尚未量測）            |

函式庫專案：[Arduino-IRremote](https://github.com/Arduino-IRremote/Arduino-IRremote)。

### 3.1 接線配置紀錄

下表記錄本項目先前採用的接線設計；發射基本功能已通過實物測試，但未對每一個接點或模組電氣特性進行獨立量測。

| 起點         | 終點               | 用途                 |
|--------------|--------------------|----------------------|
| ESP32 GPIO 4 | IR Receiver OUT    | 接收紅外線解調信號   |
| ESP32 3V3    | IR Receiver VCC    | 接收模組供電         |
| ESP32 GPIO 5 | TXS0108E A1        | 3.3 V 發射控制信號   |
| TXS0108E B1  | IR Transmitter DAT | 轉換後的發射控制信號 |
| ESP32 3V3    | TXS0108E VA        | 低壓側供電           |
| ESP32 5V     | TXS0108E VB        | 高壓側供電           |
| ESP32 5V     | IR Transmitter VCC | 發射模組供電         |
| ESP32 GND    | 各模組 GND         | 共地                 |

由於開發板的 5 V 接點有限，先前使用分線方式供電。TXS0108E 的 OE 實際接法、發射模組 DAT 輸入負載及分線接點的電氣安全未有完整量測紀錄，不應將本表視為已全面驗證的硬件原理圖。ESP32 GPIO 不可直接接入 5 V；如需更改低壓接線，應先拔除 USB 電源，不涉及電燈市電線路。

## 4. 系統運作原理

### 4.1 紅外線接收與解碼

原遙控器 → IR 接收模組 → GPIO 4 → Arduino-IRremote 解碼 → Serial Monitor 紀錄。

接收階段使用 Sunny IR Recorder v0.1，記錄 Protocol、Address、Command、Raw Data、位元長度、Gap、Duration、RAW TIMING 及補償後的 RAW ARRAY。比較多次按鍵的解碼結果後，選擇穩定的 NEC 指令供發射程式使用。

### 4.2 紅外線發射

Serial Monitor → ESP32 指令解析 → `IrSender.sendNEC()` → GPIO 5 → TXS0108E → IR 發射模組 → 電燈接收器。

程式將輸入的 ASCII 字元 `1`、`2`、`3` 對應至不同 NEC Command，所有指令共用 Address `0x80`。Arduino-IRremote 負責產生 NEC 調變信號，無需手動重現完整 RAW ARRAY。第三個參數 `0` 代表不額外發送重複幀。

## 5. 紅外線信號資料庫

| 功能                    | Protocol | Address | Command | Raw Data（LSB first） |
|-------------------------|----------|---------|---------|-----------------------|
| Power ON/OFF            | NEC      | `0x80`  | `0x01`  | `0xFE017F80`          |
| Night Light             | NEC      | `0x80`  | `0x05`  | `0xFA057F80`          |
| Color Temperature Cycle | NEC      | `0x80`  | `0x06`  | `0xF9067F80`          |

共同參數：32 bits、LSB first、NEC 標準載波 38 kHz、完整補償 RAW ARRAY 長度 67。38 kHz 為協議標準值，並非本項目以示波器量測所得的實際載波頻率。

## 6. 完整 Arduino 原始碼

**檔案：** `Sunny_IR_Transmitter.ino`  
**版本：** v0.3（保留本次對話提供的完整版本，未新增 Wi-Fi 或其他功能）

``` cpp
#define IR_SEND_PIN 5
#include <IRremote.hpp>

const uint16_t LIGHT_ADDRESS = 0x80;

void setup() {
    Serial.begin(115200);
    IrSender.begin(IR_SEND_PIN);

    Serial.println("================================");
    Serial.println("Sunny IR Transmitter v0.3");
    Serial.println("ESP32-S3-N16R8");
    Serial.println("Transmitter GPIO: 5");
    Serial.println("Status: READY");
    Serial.println("================================");
    Serial.println("1 - Power ON/OFF");
    Serial.println("2 - Night Light");
    Serial.println("3 - Color Temperature Cycle");
    Serial.println("================================");
}

void loop() {
    if (Serial.available() > 0) {
        char input = Serial.read();

        switch (input) {
            case '1':
                IrSender.sendNEC(LIGHT_ADDRESS, 0x01, 0);
                Serial.println("[TX] Power ON/OFF");
                break;

            case '2':
                IrSender.sendNEC(LIGHT_ADDRESS, 0x05, 0);
                Serial.println("[TX] Night Light");
                break;

            case '3':
                IrSender.sendNEC(LIGHT_ADDRESS, 0x06, 0);
                Serial.println("[TX] Color Temperature Cycle");
                break;

            case '\r':
            case '\n':
                break;

            default:
                Serial.println("[ERROR] Invalid command");
                break;
        }
    }
}
```

### 6.1 程式功能說明

| 程式部分                  | 實作內容                                                       |
|---------------------------|----------------------------------------------------------------|
| `IR_SEND_PIN`             | 固定發射腳位 GPIO 5，於引入函式庫前定義                        |
| `LIGHT_ADDRESS`           | 統一儲存電燈 NEC Address `0x80`                                |
| `setup()`                 | 初始化 Serial 及 IR Sender，輸出版本及操作選單；不主動發射指令 |
| `loop()`                  | 逐字元讀取 Serial 輸入                                         |
| `switch (input)`          | 將三個輸入指令對應至各自的 NEC Command                         |
| `case '\r'` / `case '\n'` | 忽略 Serial Monitor 的換行字元                                 |
| `default`                 | 遇到其他字元時顯示錯誤，不發射紅外線                           |
| `[TX]` 訊息               | 表示程式已執行發射函式，並非電燈回傳的成功確認                 |

本版沒有 Wi-Fi、網絡服務、狀態感測、資料持久化或自動排程。若一次輸入多個有效字元，程式會逐個處理，並非只執行一個整行指令。

## 7. 測試與實現紀錄

### 7.1 開關燈

- 重新採集 11 筆紀錄，其中 10 筆為完整 NEC 指令，全部為 `0x80 / 0x01 / 0xFE017F80`。
- Capture ID 2 為 UNKNOWN，長度 150 µs，疑似干擾，未納入有效 NEC 樣本。
- 完整信號長度介乎 68,700–68,800 µs。
- 使用 GPIO 5 發射 `IrSender.sendNEC(0x80, 0x01, 0)`，使用者確認電燈可正常開關。

### 7.2 小夜燈

- 重新採集 10 筆紀錄，全部為完整且一致的 NEC 指令 `0x80 / 0x05 / 0xFA057F80`。
- 完整信號長度介乎 68,800–68,900 µs，未出現 UNKNOWN。
- v0.2 以 Serial 指令 `8` 發射小夜燈信號，使用者確認運作成功。
- v0.3 改用 Serial 指令 `2`，保留原有 NEC 參數。

### 7.3 分段色溫

- 原遙控器 7 號按鍵的歷史紀錄包含 5 筆完整 NEC 指令及 1 筆 Repeat 幀。
- 5 筆完整指令均為 `0x80 / 0x06 / 0xF9067F80`，長度介乎 69,750–69,800 µs。
- Repeat 幀為 Capture ID 2，長度 12,300 µs，不是另一個獨立色溫指令。
- v0.3 已加入 `IrSender.sendNEC(LIGHT_ADDRESS, 0x06, 0)`，以 Serial 指令 `3` 觸發。
- 尚未收到使用者確認分段色溫的實際發射結果，亦未確認 v0.3 整體已燒錄成功。

### 7.4 編譯提示紀錄

曾出現以下 Arduino-IRremote 編譯提示：

``` text
INFO: Value of IR_SEND_PIN determined by SEND_PWM_BY_TIMER is: 5
```

這是 `#pragma message` 的資訊提示，並非編譯錯誤。它確認該次編譯的 IR_SEND_PIN 為 5；單憑提示不能證明燒錄或發射成功。其後使用者已確認早期發射程式的開關燈功能正常。

### 7.5 原始資料來源

| 檔案名稱                | 用途                                   |
|-------------------------|----------------------------------------|
| `貼上的文字 (1)(4).txt` | 原遙控器按鍵採集紀錄；7 號按鍵分段色溫 |
| `貼上的文字 (1)(5).txt` | 開關燈重新採集紀錄                     |
| `貼上的文字 (1)(6).txt` | 小夜燈重新採集紀錄                     |

上述統計根據各原始紀錄整理；實物發射成功狀態則根據使用者回報。原始檔案未被修改，也未嵌入本 Markdown。

## 8. 版本更新歷程

| 版本                      | 主要變更                                                                | 驗證狀態                                   |
|---------------------------|-------------------------------------------------------------------------|--------------------------------------------|
| Sunny IR Recorder v0.1    | GPIO 4 接收、NEC 解碼、RAW 資料輸出                                     | 接收及解碼成功                             |
| Sunny IR Transmitter v0.1 | GPIO 5 發射、輸入 `1` 控制電燈開關                                      | 實物測試成功                               |
| Sunny IR Transmitter v0.2 | 保留開關燈，新增輸入 `8` 控制小夜燈                                     | 小夜燈實物測試成功                         |
| Sunny IR Transmitter v0.3 | 小夜燈改為 `2`、新增 `3` 分段色溫、共用 Address、忽略換行及錯誤輸入提示 | 程式整合完成；整體燒錄及分段色溫實測待確認 |

## 9. v0.3 使用及驗收方式

1.  在 Arduino IDE 開啟 `Sunny_IR_Transmitter.ino`，使用現有已能成功燒錄的 ESP32-S3 開發板設定及 Arduino-IRremote 函式庫。
2.  燒錄第 6 節的程式，開啟 Serial Monitor，波特率設為 115200。
3.  確認輸出 `Sunny IR Transmitter v0.3` 及 `Status: READY`。
4.  輸入 `1`，確認電燈可正常開關；輸入 `2`，確認小夜燈仍正常。
5.  在正常照明狀態下，分次輸入 `3`，每次相隔約兩秒，記錄實際色溫切換順序及是否循環。
6.  確認無效輸入不會觸發電燈，並記錄約 1 m 的實際控制結果。

預期 Serial 啟動畫面：

``` text
================================
Sunny IR Transmitter v0.3
ESP32-S3-N16R8
Transmitter GPIO: 5
Status: READY
================================
1 - Power ON/OFF
2 - Night Light
3 - Color Temperature Cycle
================================
```

驗收紀錄：

- [x] ESP32 基本燒錄及 Serial 通訊（先前版本）。
- [x] GPIO 4 接收與 NEC 解碼。
- [x] GPIO 5 發射電燈開關（v0.1）。
- [x] 小夜燈發射（v0.2）。
- [x] 分段色溫解碼及 v0.3 程式整合。
- [ ] v0.3 燒錄及三個輸入指令回歸測試。
- [ ] 分段色溫實物驗證與切換順序紀錄。
- [ ] 約 1 m 控制距離驗證。

## 10. 後續開發方向（尚未實作）

完成 v0.3 驗收後，可將目前的三項 NEC 指令封裝為獨立控制函式，再加入 Wi-Fi 網絡連線、HTTP API 及網頁遙控器。日後如需擴充 Panasonic 冷氣控制，應另行採集其遙控器信號並驗證相應協議。

由於現有紅外線控制為單向傳輸，未來介面應區分「指令已發送」與「設備實際狀態」，避免將估計狀態顯示為已確認狀態。

------------------------------------------------------------------------

本文件為 2026-12-16 的開發快照。完整原始碼僅收錄目前的發射版本 v0.3；接收工具的功能有記錄，但未取得其完整原始碼，故不重建或冒充原始版本。本文未重新編譯或操作實物硬件。
