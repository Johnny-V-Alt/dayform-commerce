"""Operate only the named local WSL distro and its local Unix Docker socket."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit, urlunsplit
from dotenv import dotenv_values
from common import APP, ROOT, PYTHON, write_json
from prepare_linux_lab import LAB, REPORTS, prepare

DISTRO = "CodexShopLinuxLab"


def wsl(*arguments, output=None):
    command = ["wsl.exe", "-d", DISTRO, "-u", "root", "--", *map(str, arguments)]
    if output:
        with Path(output).open("w", encoding="utf-8") as file:
            result = subprocess.run(command, stdout=file, stderr=subprocess.STDOUT)
    else:
        result = subprocess.run(command, capture_output=True)
    if result.returncode:
        raise RuntimeError("WSL/Docker command failed; finish setup-linux-runtime.ps1 and inspect the private log.")
    if output:
        return ""
    data = result.stdout
    return data.decode("utf-16-le" if b"\x00" in data else "utf-8", errors="replace").strip()


def compose(*arguments, output=None):
    folder = wsl("wslpath", "-a", str(ROOT))
    return wsl("env", "-u", "DOCKER_HOST", "-u", "DOCKER_CONTEXT", "docker", "--host", "unix:///var/run/docker.sock", "compose",
               "--project-directory", folder, "--env-file", folder+"/.linux-lab/local.env", "-f", folder+"/compose.yml",
               "-f", folder+"/compose.local.yml", "--profile", "tools", *arguments, output=output)


def verification_environment():
    values = {k: v for k, v in dotenv_values(LAB / "local.env").items() if v is not None}
    url = urlsplit(values["DATABASE_URL"])
    # Use the same application account; no bootstrap or backup credential is
    # required for the host's ORM acceptance queries.
    values["DATABASE_URL"] = urlunsplit(url._replace(netloc=f"{url.username}:{url.password}@127.0.0.1:55435"))
    result = {**os.environ, **values, "DJANGO_SETTINGS_MODULE": "shop.settings_production",
            "STOREFRONT_DATA_DIR": str(LAB / "host-check-data"), "DAYFORM_LINUX_LAB_VERIFY": "1",
            "DAYFORM_VERIFICATION_BASE": "https://localhost:8445", "DAYFORM_VERIFICATION_CA": str(LAB / "tls/ca.pem")}
    for key in ("POSTGRES_PASSWORD", "APP_DATABASE_PASSWORD", "RESTIC_PASSWORD"):
        result.pop(key, None)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["up", "stop", "status", "verify", "persistence", "backup", "restore"])
    args = parser.parse_args()
    prepare()
    if args.action == "up":
        compose("config", "--quiet", output=REPORTS / "compose-runtime.log")
        compose("build", "web", "postgres", "backup", output=LAB / "logs/build.log")
        compose("up", "-d", "postgres", output=LAB / "logs/postgres.log")
        compose("run", "--rm", "migrate", output=LAB / "logs/migrate.log")
        compose("run", "--rm", "migrate", "python", "/app/deploy/linux/lab_seed.py", output=LAB / "logs/seed.log")
        compose("up", "-d", "web", "email", "paypal", "media", "traefik", output=LAB / "logs/start.log")
        print("Container startup commands completed. Verify readiness before reporting acceptance.")
    elif args.action == "stop":
        compose("stop", output=LAB / "logs/stop.log")
        print("Linux lab containers stopped; named volumes preserved.")
    elif args.action == "status":
        print(compose("ps"))
    elif args.action in {"verify", "persistence"}:
        command = [PYTHON, ROOT / "verify_rehearsal.py", "shop" if args.action == "verify" else "persistence"]
        result = subprocess.run(list(map(str, command)), cwd=APP, env=verification_environment())
        raise SystemExit(result.returncode)
    elif args.action == "backup":
        compose("stop", "web", "email", "paypal", output=LAB / "logs/backup-maintenance.log")
        try:
            compose("run", "--rm", "--entrypoint", "python3", "backup", "/usr/local/bin/backup_loop.py", "--once", output=LAB / "logs/backup.log")
            compose("run", "--rm", "--entrypoint", "restic", "backup", "check", "--read-data", output=REPORTS / "restic-check.log")
        finally:
            compose("up", "-d", "web", "email", "paypal", output=LAB / "logs/backup-resume.log")
        print("Container backup and full restic data check completed; inspect restore next.")
    else:
        output = compose("run", "--rm", "restore", "latest")
        receipt = next(json.loads(line) for line in output.splitlines() if line.startswith('{"database"'))
        write_json(LAB / "restore-receipt.json", receipt)
        write_json(REPORTS / "restore-receipt.json", receipt)
        print("Restored to a NEW database and recovery directory. Runtime/data equality acceptance still required.")


if __name__ == "__main__":
    main()
