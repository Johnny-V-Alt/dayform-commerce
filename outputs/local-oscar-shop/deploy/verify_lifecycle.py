"""Fault injection targets only the supervisor's owned web child."""
import json
import time
import requests
import argparse
from common import RUNTIME, EVIDENCE, write_json

parser = argparse.ArgumentParser()
parser.add_argument("--paypal-staging", action="store_true")
args = parser.parse_args()
base = "https://localhost:8443"
if args.paypal_staging:
    from staging_common import STAGE, REPORTS
    RUNTIME, EVIDENCE, base = STAGE, REPORTS, "https://localhost:8444"
before = json.loads((RUNTIME / "services.json").read_text())
(RUNTIME / "kill-web.request").write_text("acceptance")
client = requests.Session()
client.trust_env = False
client.verify = str(RUNTIME / "tls/ca.pem")
start = time.monotonic()
for _ in range(45):
    time.sleep(1)
    after = json.loads((RUNTIME / "services.json").read_text())
    if after["children"]["web"] == before["children"]["web"]:
        continue
    try:
        if client.get(base + "/health/ready/", timeout=3).status_code == 200:
            break
    except requests.RequestException:
        pass
else:
    raise RuntimeError("Web failed to recover after fault injection")
report = {"owned_web_pid_changed": True, "https_ready_after_recovery": True, "recovery_seconds": round(time.monotonic()-start, 2),
          "restarts_before": before["restarts"]["web"], "restarts_after": after["restarts"]["web"]}
write_json(EVIDENCE / "process-recovery.json", report)
print(json.dumps(report))
