#!/usr/bin/env python3
"""Send one authenticated LAN request to the Sunny IR controller."""

import argparse
from http import client
import json
from pathlib import Path
import re
import ssl
import sys

DEFAULT_CONFIG = Path(__file__).resolve().parent / "local/client.json"
HTTPS_PORT = 8443
TIMEOUT = 6
ACTIONS = {
    "power_toggle": "切換開關",
    "night_light": "小夜燈",
    "color_temp_cycle": "切換色溫",
}


def request_result(config_file, action, timeout=TIMEOUT):
    """Return the transport result and diagnostic without resending an action."""
    config = json.loads(config_file.read_text(encoding="utf-8"))
    host = config["host"]
    token = config["token"]
    if not re.fullmatch(r"[a-z0-9.-]+", host) or not re.fullmatch(r"[0-9a-f]{64}", token):
        raise ValueError("主機名稱或權杖格式錯誤")

    trust = ssl.create_default_context(cafile=str(config_file.with_name("ca.pem")))
    trust.minimum_version = ssl.TLSVersion.TLSv1_2
    controller = client.HTTPSConnection(host, HTTPS_PORT, timeout=timeout, context=trust)
    path = "/status" if action == "status" else f"/actions/{action}"
    method = "GET" if action == "status" else "POST"
    headers = {"Authorization": f"Bearer {token}", "Connection": "close"}

    try:
        try:
            controller.connect()
        except (OSError, ValueError) as error:
            return "offline", f"無法連線至 {host}:{HTTPS_PORT}（尚未送出指令）\n{error}"
        try:
            controller.request(method, path, headers=headers)
            response = controller.getresponse()
            payload = response.read(4097)
            if len(payload) > 4096:
                raise ValueError("Controller response exceeds 4096 bytes")
            data = json.loads(payload)
        except (OSError, client.HTTPException, ValueError):
            if action == "status":
                return "offline", "控制器連線檢查失敗，未收到有效回覆。"
            return "unknown", "無法確認紅外線是否已發送。請先查看燈光反應。"

        if isinstance(data, dict):
            if response.status == 401 and data.get("error") == "unauthorized":
                return "unauthorized", "控制器拒絕權杖，請核對 Pi 與 ESP32 的設定。"
            if response.status == 503 and data.get("error") == "ir_busy":
                return "busy", "控制器正在發射紅外線，本次指令未發送。"
            if response.status == 200 and data.get("ok") is True:
                if action == "status" and data.get("controller") == "sunny-ir" and data.get("protocol") == 1:
                    return "online", f"控制器在線（{host}:{HTTPS_PORT}）"
                if action != "status" and data.get("result") == "ir_sent" and data.get("action") == action:
                    return "ir_sent", f"ESP32 已回覆紅外線發射完成（{ACTIONS[action]}）。"

        if action == "status":
            return "offline", f"控制器回覆無法識別（HTTP {response.status}）。"
        return "unknown", f"無法確認紅外線是否已發送（HTTP {response.status}）。請先查看燈光反應。"
    finally:
        controller.close()


def request(config_file, action):
    result, message = request_result(config_file, action)
    return {"online": 0, "ir_sent": 0, "unknown": 2}.get(result, 1), message


def main():
    parser = argparse.ArgumentParser(description="從 Raspberry Pi 測試 Sunny IR 控制器")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="Pi 的 client.json 路徑")
    parser.add_argument("action", choices=("status", *ACTIONS))
    args = parser.parse_args()

    try:
        code, message = request(args.config, args.action)
    except (OSError, ValueError, KeyError, TypeError):
        code, message = 1, "無法載入設定。請確認 client.json 和 ca.pem 位於同一資料夾。"
    print(message, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
