"""Issue and revoke phone tokens on the Raspberry Pi."""

import argparse
import os
from pathlib import Path
import sys

from gateway.storage import DEFAULT_DB, Storage


def main():
    parser = argparse.ArgumentParser(description="管理 Sunny Smart Home 手機權杖")
    parser.add_argument("--db", type=Path, default=Path(os.environ.get("SUNNY_GATEWAY_DB", DEFAULT_DB)))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("issue", help="簽發新權杖").add_argument("label")
    commands.add_parser("revoke", help="撤銷權杖").add_argument("device_id")
    commands.add_parser("list", help="列出裝置及權杖狀態")
    args = parser.parse_args()
    db = Storage(args.db)

    if args.command == "issue":
        label = args.label.strip()
        if not label or len(label) > 80 or not label.isprintable():
            parser.error("裝置名稱須為 1 至 80 個可顯示字元")
        device_id, token = db.issue(label)
        print(f"裝置 ID  {device_id}\n權杖  {token}")
    elif args.command == "revoke":
        if not db.revoke(args.device_id):
            print("找不到這個有效裝置 ID", file=sys.stderr)
            return 1
        print("權杖已撤銷")
    else:
        for device in db.devices():
            status = "已撤銷" if device["revoked_at"] else "有效"
            print(f'{device["id"]}\t{status}\t{device["label"]}')
    return 0


if __name__ == "__main__":
    sys.exit(main())
