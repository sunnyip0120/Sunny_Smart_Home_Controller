# Sunny Smart Home Controller

以 **ESP32-S3** 為核心的智能家居控制器項目。支援 **紅外線（IR）電燈控制**，提供 Serial 操作及 Raspberry Pi 至 ESP32-S3 的區網 HTTPS 控制。

> ESP32-S3 based smart home controller. Control room lighting using NEC infrared commands through Serial or the LAN HTTPS interface.

## Current firmware — Sunny IR Transmitter v0.4.1

| Serial input | 功能 / Function | NEC Address | NEC Command | 確認狀態 |
| --- | --- | --- | --- | --- |
| `1` | 電燈開關 / Power toggle | `0x80` | `0x01` | 已通過實物測試（先前版本） |
| `2` | 小夜燈 / Night light | `0x80` | `0x05` | 已通過實物測試（先前 v0.2 使用 `8`） |
| `3` | 分段色溫 / Color temperature cycle | `0x80` | `0x06` | 已通過區網實物測試 |

所有指令均使用 NEC、32-bit、LSB first。發射 GPIO：**5**；接收測試 GPIO：**4**。Serial Monitor：**115200 baud**。

## Quick start

1. 安裝 Arduino IDE、ESP32-S3 開發板支援，以及 [Arduino-IRremote](https://github.com/Arduino-IRremote/Arduino-IRremote) 4.x 函式庫。
2. 開啟 [`firmware/Sunny_IR_Transmitter/Sunny_IR_Transmitter.ino`](firmware/Sunny_IR_Transmitter/Sunny_IR_Transmitter.ino)。
3. 使用已驗證的 ESP32-S3 開發板與 GPIO 5 發射電路燒錄。
4. 以 115200 baud 開啟 Serial Monitor，輸入 `1`、`2` 或 `3` 發送指令。

**注意：** `[TX]` 代表發射函式已執行，不代表燈具回傳確認。ESP32 GPIO 不耐 5V；修改接線前先拔除 USB 電源，不涉及市電線路。

## 屋企區網控制

使用 Raspberry Pi 透過 HTTPS 連接 ESP32-S3，逐一測試三個燈控指令。燒錄、設定及驗收步驟見 [第 2 階段 · 接通屋企區網](docs/Stage_2_LAN.md)。

## Raspberry Pi 閘道與網域

公開 API 使用 `https://smarthome.sunnyipcloud.com`。Docker Compose 部署、權杖和 Cloudflare Tunnel 步驟見 [第 3 階段 · Raspberry Pi 閘道與網域](docs/Stage_3_Gateway.md)。

## iPhone App v0.2.0

用 Xcode 開啟 [ios/SunnySmartHome.xcodeproj](ios/SunnySmartHome.xcodeproj)。App 支援 iOS 17 或以上，可切換電燈開關、小夜燈和色溫。首次使用請按[手機設定指南](docs/Stage_3_Gateway.md#iphone-app-v020)簽發和驗證專用權杖。

## Repository structure

```text
.
├── README.md
├── CHANGELOG.md
├── compose.yaml
├── gateway/
├── ios/
│   ├── App/
│   └── SunnySmartHome.xcodeproj/
├── .gitignore
├── firmware/
│   └── Sunny_IR_Transmitter/
│       └── Sunny_IR_Transmitter.ino
├── docs/
│   ├── Sunny_IR_Controller_v0.3.md
│   ├── Stage_2_LAN.md
│   └── Stage_3_Gateway.md
├── ir_codes/
│   └── light_nec_codes.json
└── lan/
    ├── controller.py
    └── setup_lan.py
```

接收測試工具為 Sunny IR Recorder v0.1；因目前沒有其可核對的完整原始碼，暫不提交推測版本。完整接線、量測紀錄及驗收狀態見 [v0.3 開發紀錄](docs/Sunny_IR_Controller_v0.3.md)。

## Roadmap

- [x] 紅外線接收及 NEC 解碼
- [x] 電燈開關及小夜燈發射實測
- [x] 分段色溫指令整合
- [x] 分段色溫發射實測
- [ ] Serial 回歸測試及距離測試
- [x] ESP32-S3 區網 HTTPS 韌體及 Pi 驗收工具
- [x] Pi 至 ESP32-S3 區網實機驗收
- [x] Pi 閘道及手機權杖程式
- [x] Pi 部署、Cloudflare Tunnel 及公開 HTTPS 權杖驗收
- [x] iPhone App v0.2.0 編譯及閘道連線測試
- [ ] 記錄 iPhone 實機使用流動數據的驗收結果
- [ ] 其他家居設備（包括冷氣）

## License

尚未選定授權條款（All rights reserved）。
