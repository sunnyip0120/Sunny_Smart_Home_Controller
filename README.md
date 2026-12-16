# Sunny Smart Home Controller

以 **ESP32-S3** 為核心的智能家居控制器項目。目前實作並記錄 **紅外線（IR）電燈控制**；Wi-Fi、網頁介面、HTTP API 及冷氣控制仍屬未來開發方向。

> ESP32-S3 based smart home controller. The current version provides serial-controlled NEC infrared commands for room lighting. Network control is planned, not yet implemented.

## Current firmware — Sunny IR Transmitter v0.3

| Serial input | 功能 / Function | NEC Address | NEC Command | 確認狀態 |
| --- | --- | --- | --- | --- |
| `1` | 電燈開關 / Power toggle | `0x80` | `0x01` | 已通過實物測試（先前版本） |
| `2` | 小夜燈 / Night light | `0x80` | `0x05` | 已通過實物測試（先前 v0.2 使用 `8`） |
| `3` | 分段色溫 / Color temperature cycle | `0x80` | `0x06` | 已解碼及整合，尚待發射實測 |

所有指令均使用 NEC、32-bit、LSB first。發射 GPIO：**5**；接收測試 GPIO：**4**。Serial Monitor：**115200 baud**。

## Quick start

1. 安裝 Arduino IDE、ESP32-S3 開發板支援，以及 [Arduino-IRremote](https://github.com/Arduino-IRremote/Arduino-IRremote) 4.x 函式庫。
2. 開啟 [`firmware/Sunny_IR_Transmitter/Sunny_IR_Transmitter.ino`](firmware/Sunny_IR_Transmitter/Sunny_IR_Transmitter.ino)。
3. 使用已驗證的 ESP32-S3 開發板與 GPIO 5 發射電路燒錄。
4. 以 115200 baud 開啟 Serial Monitor，輸入 `1`、`2` 或 `3` 發送指令。

**注意：** `[TX]` 代表發射函式已執行，不代表燈具回傳確認。ESP32 GPIO 不耐 5V；修改接線前先拔除 USB 電源，不涉及市電線路。

## Repository structure

```text
.
├── README.md
├── CHANGELOG.md
├── .gitignore
├── firmware/
│   └── Sunny_IR_Transmitter/
│       └── Sunny_IR_Transmitter.ino
├── docs/
│   └── Sunny_IR_Controller_v0.3.md
└── ir_codes/
    └── light_nec_codes.json
```

接收測試工具為 Sunny IR Recorder v0.1；因目前沒有其可核對的完整原始碼，暫不提交推測版本。完整接線、量測紀錄及驗收狀態見 [v0.3 開發紀錄](docs/Sunny_IR_Controller_v0.3.md)。

## Roadmap

- [x] 紅外線接收及 NEC 解碼
- [x] 電燈開關及小夜燈發射實測
- [x] 分段色溫指令整合
- [ ] 分段色溫發射實測、v0.3 回歸測試及距離測試
- [ ] Wi-Fi / HTTP API / 網頁遙控器
- [ ] 其他家居設備（包括冷氣）

## License

尚未選定授權條款（All rights reserved）。
