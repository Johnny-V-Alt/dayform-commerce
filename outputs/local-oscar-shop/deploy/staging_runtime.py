"""Reuse the existing proxy renderer, runners and process ownership helpers."""
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import subprocess
import time
import yaml
from common import APP, ROOT, RUNTIME, PYTHON, pg_tool, run, write_json
from staging_common import STAGE, REPORTS, stage_environment
from render_proxy import render as render_base
from rehearsal import port_open, stop_tree

PORTS = [8003, 8444, 8201, 8202, 8203, 8004, 8204, 8205, 55434]


def render():
    target = render_base(True, STAGE / "config")
    config = yaml.safe_load((target / "traefik.yml").read_text())
    config["entryPoints"] = {"web": {"address": "127.0.0.1:8003"}, "web-secure": {"address": "127.0.0.1:8444"}}
    if (STAGE / "latest-qa.json").exists():
        config["entryPoints"]["qa"] = {"address": "127.0.0.1:8004"}
    (target / "traefik.yml").write_text(yaml.safe_dump(config, sort_keys=False))
    dynamic = yaml.safe_load((target / "dynamic.yml").read_text())
    dynamic["http"]["services"]["django"]["loadBalancer"]["servers"] = [{"url": "http://127.0.0.1:8201"}]
    dynamic["http"]["services"]["django-media"]["loadBalancer"]["servers"] = [{"url": "http://127.0.0.1:8202"}]
    dynamic["tls"]["certificates"] = [{"certFile": str(STAGE / "tls/server.pem"), "keyFile": str(STAGE / "tls/server.key")}]
    for name, router in list(dynamic["http"]["routers"].items()):
        plain = {k: v for k, v in router.items() if k != "tls"}
        plain["entryPoints"] = ["web"]
        dynamic["http"]["routers"][name + "-local-http"] = plain
    if (STAGE / "latest-qa.json").exists():
        rule = "Host(`localhost`) || Host(`127.0.0.1`)"
        dynamic["http"]["services"].update({"qa": {"loadBalancer": {"servers": [{"url": "http://127.0.0.1:8204"}]}},
                                           "qa-media": {"loadBalancer": {"servers": [{"url": "http://127.0.0.1:8205"}]}}})
        dynamic["http"]["routers"].update({"qa": {"rule": rule, "entryPoints": ["qa"], "service": "qa"},
                                          "qa-media": {"rule": f"({rule}) && PathPrefix(`/media/`)", "entryPoints": ["qa"], "service": "qa-media", "priority": 100}})
    (target / "dynamic.yml").write_text(yaml.safe_dump(dynamic, sort_keys=False))
    nginx = (target / "nginx.conf").read_text()
    nginx = nginx.replace("127.0.0.1:8102", "127.0.0.1:8202").replace((RUNTIME / "app-data/media").as_posix(), (STAGE / "app-data/media").as_posix())
    nginx = nginx.replace((RUNTIME / "logs").as_posix(), (STAGE / "logs").as_posix()).replace((RUNTIME / "nginx.pid").as_posix(), (STAGE / "nginx.pid").as_posix())
    (target / "nginx.conf").write_text(nginx)
    if (STAGE / "latest-qa.json").exists():
        data = Path(json.loads((STAGE / "latest-qa.json").read_text())["data"])
        qa = nginx.replace("127.0.0.1:8202", "127.0.0.1:8205").replace((STAGE / "app-data/media").as_posix(), (data / "media").as_posix()).replace("nginx.pid", "nginx-qa.pid")
        (target / "nginx-qa.conf").write_text(qa)
    return target


def supervise():
    if not (STAGE / "prepared.json").exists():
        raise RuntimeError("Run deploy/prepare_staging.py first")
    if any(port_open(port) for port in PORTS[:-1]):
        raise RuntimeError("Staging port occupied; no existing process was stopped")
    if not port_open(55434):
        run([pg_tool("pg_ctl"), "-D", STAGE / "postgres-data", "-l", STAGE / "logs/postgres.log", "-o", "-h 127.0.0.1 -p 55434", "-w", "start"], output=REPORTS / "postgres-start.log")
    from cryptography import x509
    certificate = x509.load_pem_x509_certificate((STAGE / "tls/server.pem").read_bytes())
    if (certificate.not_valid_after_utc - datetime.now(timezone.utc)).total_seconds() < 86400:
        from prepare_rehearsal import certificates
        certificates(STAGE / "tls")
    config = render()
    nginx = next((RUNTIME / "tools/nginx-1.30.8").glob("nginx-*/nginx.exe"))
    commands = {"web": [PYTHON, ROOT / "serve_rehearsal.py"], "email": [PYTHON, ROOT / "run_worker.py", "email"],
                "paypal": [PYTHON, ROOT / "run_worker.py", "paypal"], "callback": [PYTHON, ROOT / "serve_callback.py"],
                "media": [nginx, "-p", str(nginx.parent) + "/", "-c", config / "nginx.conf"],
                "proxy": [RUNTIME / "tools/traefik-3.8.0/traefik.exe", "--configFile=" + str(config / "traefik.yml")]}
    if (STAGE / "latest-qa.json").exists():
        commands.update({"qa-web": [PYTHON, ROOT / "serve_qa.py"], "qa-media": [nginx, "-p", str(nginx.parent) + "/", "-c", config / "nginx-qa.conf"]})
    env = stage_environment()
    (STAGE / "stop.request").unlink(missing_ok=True)
    children, logs, restarts = {}, {}, {key: 0 for key in commands}
    print("PayPal SANDBOX integration: http://127.0.0.1:8003/ ; callback-only listener: 127.0.0.1:8203 (no public tunnel started)", flush=True)
    try:
        while not (STAGE / "stop.request").exists():
            for name, command in commands.items():
                process = children.get(name)
                if process is None or process.poll() is not None:
                    if process is not None:
                        restarts[name] += 1
                        time.sleep(1)
                    if name not in logs:
                        logs[name] = (STAGE / f"logs/{name}.log").open("a", encoding="utf-8")
                    children[name] = subprocess.Popen([str(a) for a in command], cwd=APP, env=env, stdin=subprocess.DEVNULL,
                        stdout=logs[name], stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            if (STAGE / "kill-web.request").exists():
                (STAGE / "kill-web.request").unlink()
                stop_tree(children["web"])
            write_json(STAGE / "services.json", {"supervisor_pid": os.getpid(), "children": {n: p.pid for n, p in children.items()}, "restarts": restarts})
            time.sleep(1)
    finally:
        for process in reversed(list(children.values())):
            stop_tree(process)
        for file in logs.values():
            file.close()
        run([pg_tool("pg_ctl"), "-D", STAGE / "postgres-data", "-m", "fast", "-w", "stop"], output=REPORTS / "postgres-stop.log")
        write_json(REPORTS / "stopped.json", {"all_ports_released": not any(port_open(p) for p in PORTS)})
        (STAGE / "stop.request").unlink(missing_ok=True)


def stop():
    (STAGE / "stop.request").write_text("stop")
    for _ in range(35):
        if not any(port_open(p) for p in PORTS):
            print("Sandbox integration stopped; data preserved.")
            return
        time.sleep(1)
    raise RuntimeError("Staging stop timed out; inspect its private logs")
