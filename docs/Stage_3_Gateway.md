# 第 3 階段 · Raspberry Pi 閘道與網域

`https://smarthome.sunnyipcloud.com` → Cloudflare Tunnel → Pi 的 `127.0.0.1:8091` → 區網 HTTPS → ESP32-S3。

## 在 Raspberry Pi 用 Docker Compose 部署

將第 2 階段的 `client.json` 和 `ca.pem` 保留在 Pi 的 `~/sunny-ir-lan`。先確認 `getent ahostsv4 sunny-ir.local` 能解析 ESP32，並確認正在運行的 Avahi 提供 `/run/avahi-daemon/socket`。

若 Pi 尚未安裝 Docker，Raspberry Pi OS Trixie 可用 `sudo apt install docker.io docker-compose avahi-daemon` 安裝，再執行 `sudo systemctl enable --now docker avahi-daemon`。若已安裝 Docker，先執行 `sudo docker compose version` 檢查 Compose。

在你平時使用的 Pi 帳戶執行下列指令。Docker 會以同一個 UID 和 GID 在容器內讀取 Pi 的 ESP32 設定。

```bash
git clone --branch stage-3-gateway https://github.com/sunnyip0120/Sunny_Smart_Home_Controller.git ~/sunny-smart-home-gateway
cd ~/sunny-smart-home-gateway
mkdir -p -m 700 gateway/local/state
printf 'SUNNY_UID=%s\nSUNNY_GID=%s\nSUNNY_IR_DIR=%s\n' "$(id -u)" "$(id -g)" "$HOME/sunny-ir-lan" > .env
sudo docker compose up -d --build --wait
sudo docker compose ps
```

容器使用 Pi 的主機網絡並只在 `127.0.0.1:8091` 監聽。它透過唯讀掛載讀取 ESP32 憑證和權杖，以及主機的 Avahi socket。SQLite 寫入 `gateway/local/state/gateway.sqlite3`，容器重建後仍保留已簽發的權杖及指令紀錄。公開網域仍由 Pi 上的 Cloudflare Tunnel 連入。

從 Pi 執行 `curl -i http://127.0.0.1:8091/v1/status`，預期收到 HTTP 401 及 `unauthorized`。如果容器未啟動，執行 `sudo docker compose logs --tail=50 gateway` 查看錯誤。更新版本時，在同一專案目錄執行 `git pull --ff-only` 和 `sudo docker compose up -d --build --wait`。

## 簽發和管理手機權杖

在 Pi 的專案目錄執行以下指令。每部手機各簽發一個權杖，將權杖輸入 iPhone App 的設定。裝置 ID 用於列出和撤銷該權杖。

```bash
sudo docker compose exec gateway python -m gateway.tokens issue "我的 iPhone"
sudo docker compose exec gateway python -m gateway.tokens list
```

使用 `sudo docker compose exec gateway python -m gateway.tokens revoke 裝置ID` 撤銷指定權杖。只有簽發時會顯示完整權杖，Pi 的 SQLite 儲存 SHA-256 雜湊。

### 發佈前測試

在 Pi 建立一個專用驗收權杖。將下方 `read` 讀取的權杖輸入 Terminal，畫面不會顯示輸入內容。第一條請求預期回覆 `controller_online:true`。只測這個端點時，電燈維持原狀。

```bash
read -rsp '驗收權杖  ' TOKEN
printf '\n'
printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" | curl --config - -fsS http://127.0.0.1:8091/v1/status
unset TOKEN
```

## Cloudflare Tunnel

先確認 Pi 的閘道本機驗收成功，以及選定的 `cloudflared` 連接器和閘道都在 Pi 的同一主機網絡內。若連接器以 Docker bridge 運行，容器的 `127.0.0.1` 指向容器本身，需先確認現有 Tunnel 的網絡配置。

在 [Cloudflare Dashboard](https://dash.cloudflare.com/) 開啟 **Networking → Tunnels**，選擇 Raspberry Pi 上的現有 Tunnel。在 **Routes → Add route → Published application** 加入以下設定。

| 欄位 | 值 |
| --- | --- |
| Subdomain | `smarthome` |
| Domain | `sunnyipcloud.com` |
| Service | HTTP |
| Origin URL | `127.0.0.1:8091` |

從外部連線使用 `https://smarthome.sunnyipcloud.com/v1/status`。未認證時應收到帶有 `{"error":"unauthorized","ok":false}` 的 HTTP 401。用手機流動數據驗收後，再以有效權杖確認 `controller_online:true`，撤銷驗收權杖後應回覆 HTTP 401。

## API

受保護端點需要 `Authorization: Bearer <手機權杖>`。回覆一律包含 `Cache-Control: no-store`。如果 Cloudflare 有覆蓋所有子網域的強制快取規則，請為 `smarthome.sunnyipcloud.com` 的 `/v1/*` 設定略過快取。公開端點回覆 JSON，供 App 直接使用。

| 方法與路徑 | 行為 |
| --- | --- |
| GET `/v1/status` | 回覆 `controller_online` 和當次檢查時間 |
| POST `/v1/lights/room/actions` | 接收 UUID `request_id` 和 `action`，回覆處理結果 |
| GET `/v1/lights/room/actions/{request_id}` | 以發出指令的手機權杖查詢同一個結果 |

`action` 支援 `power_toggle`、`night_light` 和 `color_temp_cycle`。在 Pi 上的實機測試可使用同一個 UUID 重複送出同一操作，燈只應切換一次。用同一 ID 改成另一個有效操作應得到 409，未知操作應得到 400。ESP32 在發送前無法連線時回覆 503。閘道在派送後失去回覆時將指令記為 `unknown`。Pi 重啟時，尚未有確定結果的舊指令也會轉為 `unknown`，無需重新派送。

狀態 `ir_sent` 表示 ESP32 完成紅外線發射，實際燈光由現場確認。測試完成後可以撤銷驗收權杖。

## Tunnel 回覆 502 時

如果 Pi 本機的 `/v1/status` 回覆 401，但公開網址回覆 502，先檢查連接器日誌。若出現 `dial tcp 127.0.0.1:8091: connect: connection refused`，檢查連接器和閘道是否共用主機網絡。

本次部署使用專屬的 `cloudflared` 容器。在連接器的 Compose 檔保留原有映像、啟動指令和權杖來源，將 `services.cloudflared.network_mode` 設為 `host`，移除該服務的 `networks` 欄位。兩者同時存在會令 Compose 驗證失敗。其他服務仍需使用的網絡宣告應保留。

在**連接器**的 Compose 目錄執行以下指令。閘道仍然只監聽 `127.0.0.1:8091`。

```bash
docker compose config -q && docker compose up -d --no-deps cloudflared
curl -i https://smarthome.sunnyipcloud.com/v1/status
```

## iPhone App v0.2.0

用 Xcode 開啟 [SunnySmartHome.xcodeproj](../ios/SunnySmartHome.xcodeproj)，選擇 SunnySmartHome scheme。最低系統版本為 iOS 17。實機安裝時在 Signing & Capabilities 選擇開發團隊。

1. 在 Pi 上按上面的步驟簽發手機專用權杖。完整權杖只顯示一次。
2. 確認 App 顯示 `https://smarthome.sunnyipcloud.com`，貼上 64 個字元的權杖，按「測試連線」。
3. 顯示「連線成功」後按「完成設定」。App 會將權杖儲存在該裝置的鑰匙圈，舊網域的權杖不會自動轉移。
4. 在「房間電燈」選擇切換開關、小夜燈或切換色溫。如無法確認指令結果，先檢查現場燈光，以免再次切換。

「清除本機權杖」只移除手機內的副本。要停用權杖，需在 Pi 使用裝置 ID 執行撤銷指令。

## 2026-12-17 驗收紀錄

| 測試 | 結果 |
| --- | --- |
| Pi 本機及公開 HTTPS 查詢狀態 | 有效權杖回覆 HTTP 200，`controller_online: true` |
| 未提供權杖或使用已撤銷的驗收權杖 | HTTP 401，`unauthorized` |
| App v0.2.0 | Debug 和 Release 編譯通過，模擬器顯示新網域 |
| Swift 連線程式 | 成功查詢 ESP32 狀態，撤銷驗收權杖後拒絕存取 |

使用者確認已完成測試。未單獨記錄流動數據測試結果。
