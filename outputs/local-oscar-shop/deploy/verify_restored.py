"""Temporarily route HTTPS to the restored database AND restored media.

The original deployment is paused, then resumed in finally. Only the restored
database receives the extra acceptance order. No backup database is overwritten.
"""
import json
import os
from pathlib import Path
import subprocess
import time
import yaml
from common import APP, ROOT, RUNTIME, PYTHON, EVIDENCE, environment, manage, write_json
from backup_restore import paused, hashes
from rehearsal import stop_tree, port_open

receipt = json.loads((RUNTIME / "latest-restore.json").read_text())
stage = Path(receipt["restored_directory"])
env = environment(receipt["database"])
env.update(REHEARSAL_PORT="8103", STOREFRONT_DATA_DIR=str(stage))
manage("collectstatic", "--noinput", env=env, output=EVIDENCE / "restored-static.log")
manage("run_email_worker", "--once", env=env, output=EVIDENCE / "restored-email.log")
manage("run_payment_worker", "--once", env=env, output=EVIDENCE / "restored-paypal.log")
nginx = next((RUNTIME / "tools/nginx-1.30.8").glob("nginx-*/nginx.exe"))
config = RUNTIME / "config/dynamic.yml"
old = config.read_text(encoding="utf-8")
dynamic = yaml.safe_load(old)
dynamic["http"]["services"]["django"]["loadBalancer"]["servers"] = [{"url": "http://127.0.0.1:8103"}]
dynamic["http"]["services"]["django-media"]["loadBalancer"]["servers"] = [{"url": "http://127.0.0.1:8104"}]
restore_nginx = (RUNTIME / "config/nginx.conf").read_text(encoding="utf-8")
restore_nginx = restore_nginx.replace("127.0.0.1:8102", "127.0.0.1:8104").replace((RUNTIME / "app-data/media").as_posix(), (stage / "media").as_posix()).replace("nginx.pid", "nginx-restored.pid")
nginx_path = RUNTIME / "config/nginx-restored.conf"
nginx_path.write_text(restore_nginx, encoding="utf-8")
if any(port_open(port) for port in (8103, 8104)):
    raise RuntimeError("Restore acceptance ports occupied; no process stopped")

def replace(text):
    temp = config.with_suffix(".tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(config)

processes = []
with (RUNTIME / "logs/restored-runtime.log").open("a", encoding="utf-8") as log, paused():
    try:
        assert not port_open(8101), "Original web must be stopped before rerouting"
        for args in ([PYTHON, ROOT / "serve_rehearsal.py"], [nginx, "-p", str(nginx.parent) + "/", "-c", nginx_path]):
            processes.append(subprocess.Popen([str(a) for a in args], cwd=APP, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW))
        replace(yaml.safe_dump(dynamic, sort_keys=False))
        os.environ["REHEARSAL_ACCEPTANCE_DATABASE"] = receipt["database"]
        import verify_rehearsal as verify
        # Static verification reads from the restored media's own NGINX server.
        for _ in range(30):
            try:
                if verify.session().get(verify.BASE + "/health/ready/", timeout=3).status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(1)
        else:
            raise RuntimeError("Restored HTTPS runtime did not become ready")
        verify.read_checks()
        verify.persistence()
        order = verify.shopping("restored-shopping")
        assert hashes(stage / "media") == json.loads((stage / "manifest.json").read_text())["media"]
        report = {"database": receipt["database"], "restored_https_checks": len(verify.checks), "new_order_number": order["number"],
                  "checkout_on_restored_database": True, "served_restored_media": True, "original_web_paused_during_check": True}
        write_json(EVIDENCE / "restored-runtime.json", report)
        print(json.dumps(report))
    finally:
        replace(old)
        for process in reversed(processes):
            stop_tree(process)
