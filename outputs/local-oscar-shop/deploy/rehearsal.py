"""Own only rehearsal services; preserve the normal localhost:8001 store."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import socket
import subprocess
import time

import psutil
from common import APP, ROOT, RUNTIME, PYTHON, EVIDENCE, environment, pg_tool, run, write_json
from render_proxy import render


def port_open(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=.3):
            return True
    except OSError:
        return False


def stop_tree(process):
    if process.poll() is not None:
        return
    try:
        children = psutil.Process(process.pid).children(recursive=True)
        for child in reversed(children):
            child.terminate()
        process.terminate()
        process.wait(timeout=5)
    except (psutil.NoSuchProcess, ProcessLookupError):
        pass
    except subprocess.TimeoutExpired:
        process.kill()


def supervise():
    if not (RUNTIME / "prepared.json").exists():
        raise RuntimeError("Run prepare_rehearsal.py first")
    if any(port_open(port) for port in [8080, 8443, 8101, 8102]):
        raise RuntimeError("A rehearsal port is already occupied; no existing service was stopped")
    pause = RUNTIME / "pause.request"
    if pause.exists():
        try:
            owner = json.loads(pause.read_text())
            active = abs(psutil.Process(owner["pid"]).create_time() - owner["created"]) < .01
        except (ValueError, KeyError, psutil.NoSuchProcess):
            active = False
        if not active:
            pause.unlink()
            (RUNTIME / "paused.json").unlink(missing_ok=True)
    config = render()
    env = environment()
    from cryptography import x509
    certificate = x509.load_pem_x509_certificate((RUNTIME / "tls/server.pem").read_bytes())
    if (certificate.not_valid_after_utc - datetime.now(timezone.utc)).total_seconds() < 86400:
        from prepare_rehearsal import certificates
        certificates()
    if not port_open(55433):
        run([pg_tool("pg_ctl"), "-D", RUNTIME / "postgres-data", "-l", RUNTIME / "logs/postgres.log", "-o", "-h 127.0.0.1 -p 55433", "-w", "start"], output=EVIDENCE / "postgres-restart.log")
    nginx = next((RUNTIME / "tools/nginx-1.30.8").glob("nginx-*/nginx.exe"))
    commands = {
        "web": [PYTHON, "-X", "utf8", ROOT / "serve_rehearsal.py"],
        "email": [PYTHON, "-X", "utf8", ROOT / "run_worker.py", "email"],
        "paypal": [PYTHON, "-X", "utf8", ROOT / "run_worker.py", "paypal"],
        "media": [nginx, "-p", str(nginx.parent) + "/", "-c", config / "nginx.conf"],
        "proxy": [RUNTIME / "tools/traefik-3.8.0/traefik.exe", "--configFile=" + str(config / "traefik.yml")],
        "backup": [PYTHON, "-X", "utf8", ROOT / "backup_worker.py"],
    }
    (RUNTIME / "stop.request").unlink(missing_ok=True)
    children, restarts, logs = {}, {name: 0 for name in commands}, {}
    print("Production rehearsal: https://localhost:8443/ (local CA; no Windows trust changes)", flush=True)
    try:
        while not (RUNTIME / "stop.request").exists():
            paused = (RUNTIME / "pause.request").exists()
            for name, command in commands.items():
                process = children.get(name)
                if paused and name in {"web", "email", "paypal"}:
                    if process is not None:
                        stop_tree(process)
                    continue
                if process is None or process.poll() is not None:
                    if process is not None:
                        restarts[name] += 1
                        time.sleep(1)
                    if name not in logs:
                        logs[name] = (RUNTIME / f"logs/{name}.log").open("a", encoding="utf-8")
                    children[name] = subprocess.Popen([str(value) for value in command], cwd=APP, env=env, stdin=subprocess.DEVNULL, stdout=logs[name], stderr=subprocess.STDOUT,
                                                      creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            if paused:
                write_json(RUNTIME / "paused.json", {"paused": True})
            else:
                (RUNTIME / "paused.json").unlink(missing_ok=True)
            if (RUNTIME / "kill-web.request").exists():
                (RUNTIME / "kill-web.request").unlink()
                stop_tree(children["web"])
            write_json(RUNTIME / "services.json", {"supervisor_pid": os.getpid(), "checked_at": datetime.now(timezone.utc).isoformat(), "children": {name: process.pid for name, process in children.items()}, "restarts": restarts})
            time.sleep(1)
    finally:
        for process in reversed(list(children.values())):
            stop_tree(process)
        for log in logs.values():
            log.close()
        run([pg_tool("pg_ctl"), "-D", RUNTIME / "postgres-data", "-m", "fast", "-w", "stop"], output=EVIDENCE / "postgres-stop.log")
        write_json(RUNTIME / "stopped.json", {"stopped_at": datetime.now(timezone.utc).isoformat(), "ports": {str(port): port_open(port) for port in [8080,8443,8101,8102,55433]}})
        (RUNTIME / "stop.request").unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["supervise", "stop", "status"])
    args = parser.parse_args()
    if args.action == "supervise":
        supervise()
    elif args.action == "stop":
        (RUNTIME / "stop.request").write_text("stop", encoding="utf-8")
        for _ in range(30):
            if not any(port_open(port) for port in [8080,8443,8101,8102,55433]):
                print("All rehearsal listeners stopped; data preserved.")
                return
            time.sleep(1)
        raise RuntimeError("Timed out stopping rehearsal; inspect deploy/.runtime/logs")
    else:
        print(json.dumps({"ports": {str(port): port_open(port) for port in [8080,8443,8101,8102,55433]}}))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Rehearsal stopped; data preserved.")
