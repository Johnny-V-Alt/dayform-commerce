"""Local lifecycle, credential status and optional callback-only tunnel."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import requests
from common import RUNTIME, write_json
from staging_common import STAGE, REPORTS, PAYPAL_KEYS, stage_environment, manage_stage
from staging_runtime import supervise, stop, PORTS, port_open

VERSION = "2026.11.2"
URL = f"https://github.com/cloudflare/cloudflared/releases/download/{VERSION}/cloudflared-windows-amd64.exe"
SHA256 = "555b46c85582461d189cac30d14ad05480d612613801be9f110b8ce08c5b2113"


def tunnel_tool():
    return RUNTIME / "tools" / f"cloudflared-{VERSION}.exe"


def install_tunnel():
    file = tunnel_tool()
    if not file.exists():
        client = requests.Session(); client.trust_env = False
        response = client.get(URL, timeout=90); response.raise_for_status()
        file.write_bytes(response.content)
    assert hashlib.sha256(file.read_bytes()).hexdigest() == SHA256, "cloudflared publisher checksum differs"
    subprocess.run([str(file), "--version"], check=True)
    write_json(REPORTS / "cloudflared.json", {"version": VERSION, "url": URL, "sha256": SHA256, "publisher_checksum_verified": True, "public_tunnel_started": False})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["start", "stop", "status", "remote-check", "install-tunnel", "tunnel"])
    args = parser.parse_args()
    if args.action == "start":
        supervise()
    elif args.action == "stop":
        stop()
    elif args.action == "status":
        env = stage_environment()
        print(json.dumps({"ports": {str(p): port_open(p) for p in PORTS}, "sandbox": True, "credentials": {key: bool(env.get(key)) for key in PAYPAL_KEYS}}))
    elif args.action == "remote-check":
        env = stage_environment()
        if not (env["PAYPAL_CLIENT_ID"] and env["PAYPAL_CLIENT_SECRET"]):
            write_json(REPORTS / "remote-status.json", {"state": "blocked", "reason": "sandbox_credentials_missing", "remote_api_attempted": False})
            print("BLOCKED: Sandbox Client ID/Secret are missing. No remote API request was attempted.")
            raise SystemExit(2)
        manage_stage("check_paypal", "--remote", output=REPORTS / "remote-authentication.log")
        write_json(REPORTS / "remote-status.json", {"state": "authenticated", "remote_api_attempted": True, "payment_or_callback_verified": False})
        print("Sandbox authentication passed. This does not verify a payment, refund or callback.")
    elif args.action == "install-tunnel":
        install_tunnel()
    else:
        if not tunnel_tool().exists() or not port_open(8203):
            raise RuntimeError("Install the official tunnel tool and start staging first")
        # Explicit command only; never started by normal staging startup.
        subprocess.run([str(tunnel_tool()), "--no-autoupdate", "tunnel", "--url", "http://127.0.0.1:8203", "--protocol", "http2", "--metrics", "127.0.0.1:0"], check=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
