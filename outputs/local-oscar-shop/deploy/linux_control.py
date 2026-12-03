"""Build, migrate once, then start services. No volume deletion commands."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
from dotenv import dotenv_values
from common import ROOT
from render_proxy import render


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["check", "up", "stop", "status", "backup"])
    args = parser.parse_args()
    path = ROOT / ".env"
    if not path.exists():
        raise SystemExit("Create deploy/.env from production.env.example and fill required values.")
    values = dotenv_values(path)
    required = ("SHOP_DOMAIN", "ACME_EMAIL", "DJANGO_SECRET_KEY", "POSTGRES_PASSWORD", "APP_DATABASE_PASSWORD", "DATABASE_URL", "RESTIC_PASSWORD")
    if any(not values.get(key) or "REPLACE_" in values[key] or "example.com" in values[key] for key in required):
        raise SystemExit("Production configuration still contains placeholders; no services were changed.")
    if values["POSTGRES_PASSWORD"] == values["APP_DATABASE_PASSWORD"]:
        raise SystemExit("Use different bootstrap administrator and application database passwords.")
    os.environ.update({k: v for k, v in values.items() if v is not None})
    render(False, ROOT / "config")
    if not shutil.which("docker"):
        raise SystemExit("Docker is unavailable. Rendered files only; containers were NOT validated.")
    command = ["docker", "compose", "--env-file", str(path), "-f", str(ROOT / "compose.yml")]
    def run(*arguments):
        subprocess.run([*command, *arguments], check=True)
    run("config", "--quiet")
    if args.action == "up":
        run("build")
        run("up", "-d", "postgres")
        run("run", "--rm", "migrate")
        run("up", "-d", "web", "email", "paypal", "media", "traefik", "backup")
    elif args.action == "stop":
        run("stop")
    elif args.action == "status":
        run("ps")
    elif args.action == "backup":
        run("stop", "web", "email", "paypal", "backup")
        try:
            run("run", "--rm", "--entrypoint", "python3", "backup", "/usr/local/bin/backup_loop.py", "--once")
        finally:
            run("up", "-d", "web", "email", "paypal", "backup")


if __name__ == "__main__":
    main()
