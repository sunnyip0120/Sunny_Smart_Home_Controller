# 第 2 階段 · 接通屋企區網

Raspberry Pi 在屋企區網連到 ESP32-S3 的 HTTPS 控制服務。ESP32 收到有效指令後使用 GPIO 5 發射 NEC 紅外線，再回覆 Pi。Serial Monitor 的 `1`、`2`、`3` 也可以繼續使用。

## 1. 在 MacBook 準備設定

從這個分支開啟專案。在 Arduino IDE 安裝 Espressif 的 `esp32` 3.3.12 開發板套件，以及 Arduino-IRremote（確定版本為 4.5.0）。將 ESP32 連到 MacBook，準備原本用於 v0.3 的開發板及 USB 設定。ESP32-S3 使用 2.4 GHz Wi‑Fi，Raspberry Pi 可以用 Wi‑Fi 或有線連到同一屋企區網。

在專案根目錄開啟 Terminal，執行以下指令。

```bash
python3 lan/setup_lan.py
```

按本機提示輸入屋企 Wi‑Fi 名稱及密碼。程式會產生 ESP32 的 `LanSecrets.h`，以及 Pi 需要的 `lan/local/client.json` 和 `lan/local/ca.pem`。預設使用 `sunny-ir.local:8443`。如果你的區網無法解析 `.local`，可在路由器為 ESP32 做 DHCP 位址保留，再以 `python3 lan/setup_lan.py --ip 192.168.1.50` 重新產生設定，將示例 IP 換成實際預留位址。重新產生前先備份及移走三個舊設定檔。

三個設定檔已加入 Git 忽略規則，請保留在你的裝置。控制器憑證有效期一年，到期後重新產生設定、燒錄並更新 Pi 檔案。

## 2. 燒錄 ESP32

用 Arduino IDE 開啟 `firmware/Sunny_IR_Transmitter/Sunny_IR_Transmitter.ino`，上傳到 ESP32-S3-N16R8。開啟 Serial Monitor，波特率設為 **115200**。重啟 ESP32，確認出現 `[Wi-Fi] IP …` 和 `[HTTPS] Listening on port 8443`。Serial 會顯示 Wi‑Fi MAC，可用於 DHCP 位址保留。用 Pi 執行 `status` 確認 TLS 握手和權杖驗證。

## 3. 在 Pi 執行驗收

Pi 需要 Python 3，毋須額外安裝 Python 套件。從 MacBook 把權杖、CA 憑證及測試程式經 SSH 複製到 Pi。下面的 `admin@raspberrypi.local` 是登入位址示例，請按你的帳戶及 Pi 位址修改。

```bash
PI=admin@raspberrypi.local
ssh "$PI" 'mkdir -p -m 700 ~/sunny-ir-lan'
scp lan/controller.py lan/local/client.json lan/local/ca.pem "${PI}:sunny-ir-lan/"
ssh "$PI"
```

在 Pi 先測 `status`。確認在線後，逐條執行燈控指令並觀察燈光。

```bash
cd ~/sunny-ir-lan
chmod 600 client.json
python3 controller.py --config client.json status
python3 controller.py --config client.json power_toggle
python3 controller.py --config client.json night_light
python3 controller.py --config client.json color_temp_cycle
```

| 操作 | Pi 預期回覆 | 現場核對 |
| --- | --- | --- |
| `status` | 控制器在線 | 燈光維持原狀 |
| `power_toggle` | ESP32 已回覆紅外線發射完成 | 電燈切換開關 |
| `night_light` | ESP32 已回覆紅外線發射完成 | 電燈切換至小夜燈模式 |
| `color_temp_cycle` | ESP32 已回覆紅外線發射完成 | 在正常照明模式下記下色溫變化及循環順序 |
| ESP32 暫時斷電，再執行 `status` | 無法連線 | 確認 Pi 沒有發出燈光操作 |
| ESP32 恢復供電，再執行 `status` | 控制器在線 | 再手動發送一個指令，確認恢復控制 |

如果 ESP32 顯示 IP 而 Pi 回報 `.local` 名稱無法解析，先在 Pi 執行 `getent hosts sunny-ir.local`。Pi 需要支援 mDNS，兩部裝置也需要容許區網裝置互相通訊。可使用上面的 DHCP 保留位址方法連線。

如果 v0.4 的 Serial 出現 `ESP_ERR_MBEDTLS_X509_CRT_PARSE_FAILED`，更新至 v0.4.1 後，在 MacBook 的專案根目錄備份三個舊設定檔並重新產生憑證。

```bash
backup="$(mktemp -d lan/local/backup.XXXXXX)"
mv firmware/Sunny_IR_Transmitter/LanSecrets.h lan/local/ca.pem lan/local/client.json "$backup/"
python3 lan/setup_lan.py
```

如果原先指定了固定 IP 或自訂名稱，產生時再使用原有的 `--ip` 或 `--hostname` 參數。用 Arduino IDE 燒錄已更新的韌體，將新產生的 `ca.pem` 和 `client.json` 複製到 Pi，再執行 `status`。

Pi 使用專用 CA 驗證 ESP32 的憑證和名稱，並在 HTTPS 上發送區網專用 Bearer 權杖。ESP32 的回覆確認紅外線發射函式已完成，燈光結果由現場觀察。若傳送後沒有收到有效回覆，指令結果會顯示為無法確認，請先看燈光反應再決定是否重新操作。

## Pi 與 ESP32 的 API

| 方法 | 路徑 | 成功回覆 |
| --- | --- | --- |
| GET | `/status` | `{"ok":true,"controller":"sunny-ir","protocol":1}` |
| POST | `/actions/power_toggle` | `{"ok":true,"result":"ir_sent","action":"power_toggle"}` |
| POST | `/actions/night_light` | `{"ok":true,"result":"ir_sent","action":"night_light"}` |
| POST | `/actions/color_temp_cycle` | `{"ok":true,"result":"ir_sent","action":"color_temp_cycle"}` |

使用 `Authorization: Bearer <Pi 專用權杖>`，POST 請求不用加入內容。權杖錯誤回覆 HTTP 401，發射器忙碌回覆 HTTP 503。

## 實機驗收紀錄

2026-12-17，使用者確認 Pi 已透過屋企區網連到 ESP32-S3 v0.4.1，並完成電燈開關、小夜燈、分段色溫及 ESP32 斷電重連測試。
