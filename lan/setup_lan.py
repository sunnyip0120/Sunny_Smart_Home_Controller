#!/usr/bin/env python3
"""Generate local Wi-Fi settings, a controller certificate, and Pi credentials."""

import argparse
from getpass import getpass
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile

LAN_DIR = Path(__file__).resolve().parent
LOCAL_DIR = LAN_DIR / "local"
HEADER = LAN_DIR.parent / "firmware/Sunny_IR_Transmitter/LanSecrets.h"


def run_openssl(directory, *args):
    try:
        subprocess.run(["openssl", *args], cwd=directory, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr.strip() or "OpenSSL 未能產生區網憑證。") from None


def generate_certificate(directory, host, ip):
    (directory / "ca.cnf").write_text(
        "[req]\nprompt=no\ndistinguished_name=dn\nx509_extensions=ca\n"
        "[dn]\nCN=Sunny IR Controller Local CA\n"
        "[ca]\nbasicConstraints=critical,CA:TRUE,pathlen:0\n"
        "keyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n",
        encoding="ascii",
    )
    san = f"DNS:{host}" + (f",IP:{ip}" if ip else "")
    (directory / "server.ext").write_text(
        "basicConstraints=critical,CA:FALSE\n"
        "keyUsage=critical,digitalSignature,keyEncipherment\n"
        "extendedKeyUsage=serverAuth\n"
        "subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n"
        f"subjectAltName={san}\n",
        encoding="ascii",
    )
    for name in ("ca", "server"):
        run_openssl(directory, "genpkey", "-algorithm", "RSA", "-pkeyopt",
                    "rsa_keygen_bits:2048", "-out", f"{name}.key")
    run_openssl(directory, "req", "-new", "-x509", "-sha256", "-days", "730",
                "-key", "ca.key", "-config", "ca.cnf", "-out", "ca.pem")
    run_openssl(directory, "req", "-new", "-key", "server.key",
                "-subj", f"/CN={host}", "-out", "server.csr")
    run_openssl(directory, "x509", "-req", "-sha256", "-days", "365",
                "-in", "server.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial",
                "-extfile", "server.ext", "-out", "server.pem")
    run_openssl(directory, "x509", "-in", "server.pem", "-outform", "DER", "-out", "server.der")
    run_openssl(directory, "pkcs8", "-topk8", "-nocrypt", "-in", "server.key",
                "-outform", "DER", "-out", "server-key.der")


def cpp_string(value):
    return '"' + "".join(f"\\{byte:03o}" for byte in value.encode("utf-8")) + '"'


def cpp_byte_array(name, value):
    rows = []
    for offset in range(0, len(value), 12):
        row = ", ".join(f"0x{byte:02x}" for byte in value[offset:offset + 12])
        rows.append(f"    {row},\n")
    return f"static constexpr uint8_t {name}[] = {{\n" + "".join(rows) + "};\n"


def create_private_files(files):
    created = []
    try:
        for path, contents in files.items():
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            created.append(path)
            with os.fdopen(descriptor, "w", encoding="utf-8") as output:
                output.write(contents)
    except OSError:
        for path in created:
            path.unlink()
        raise


def main():
    parser = argparse.ArgumentParser(description="建立 ESP32 和 Raspberry Pi 的區網設定")
    parser.add_argument("--hostname", default="sunny-ir", help="不含 .local 的 mDNS 名稱")
    parser.add_argument("--ip", type=IPv4Address, help="路由器預留給 ESP32 的固定 IPv4")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", args.hostname):
        parser.error("--hostname 請填寫有效的小寫主機名稱，例如 sunny-ir")
    if not shutil.which("openssl"):
        parser.error("找不到 openssl")
    if any(path.exists() for path in (HEADER, LOCAL_DIR / "ca.pem", LOCAL_DIR / "client.json")):
        parser.error("已存在區網設定。要更換設定，請先備份並移走原來的設定檔。")

    ssid = input("屋企 Wi-Fi 名稱（SSID）: ")
    password = getpass("Wi-Fi 密碼: ")
    password_length = len(password.encode("utf-8"))
    is_hex_psk = re.fullmatch(r"[0-9a-fA-F]{64}", password)
    if not 1 <= len(ssid.encode("utf-8")) <= 32 or "\x00" in ssid:
        parser.error("Wi-Fi 名稱須為 1 至 32 位元組")
    if "\x00" in password or not (8 <= password_length <= 63 or is_hex_psk):
        parser.error("請輸入 WPA2/WPA3 個人網絡密碼")

    host = f"{args.hostname}.local"
    token = secrets.token_hex(32)
    with tempfile.TemporaryDirectory(prefix="sunny-ir-") as temporary:
        directory = Path(temporary)
        generate_certificate(directory, host, args.ip)
        certificate = (directory / "server.der").read_bytes()
        private_key = (directory / "server-key.der").read_bytes()
        ca = (directory / "ca.pem").read_text(encoding="ascii")

    header = (
        "#pragma once\n"
        "#include <stdint.h>\n"
        f"static constexpr char LAN_HOST_LABEL[] = {cpp_string(args.hostname)};\n"
        f"static constexpr char LAN_WIFI_SSID[] = {cpp_string(ssid)};\n"
        f"static constexpr char LAN_WIFI_PASSWORD[] = {cpp_string(password)};\n"
        f"static constexpr char LAN_AUTHORIZATION[] = \"Bearer {token}\";\n"
        f"{cpp_byte_array('LAN_CERTIFICATE', certificate)}"
        f"{cpp_byte_array('LAN_PRIVATE_KEY', private_key)}"
    )
    client = {"host": str(args.ip) if args.ip else host, "token": token}
    LOCAL_DIR.mkdir(mode=0o700, exist_ok=True)
    create_private_files({
        HEADER: header,
        LOCAL_DIR / "ca.pem": ca,
        LOCAL_DIR / "client.json": json.dumps(client) + "\n",
    })
    print(f"已建立 ESP32 設定及 Pi 憑證。Pi 連線位址為 https://{client['host']}:8443")


if __name__ == "__main__":
    main()
