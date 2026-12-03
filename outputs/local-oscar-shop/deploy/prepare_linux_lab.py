"""Prepare private local Compose inputs, with external services disabled."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import requests
import yaml
from common import APP, ROOT, PYTHON, run, write_json
from prepare_rehearsal import certificates
from render_proxy import render

LAB = ROOT / ".linux-lab"
REPORTS = APP / "evidence/linux"
REPORTS.mkdir(parents=True, exist_ok=True)
IMAGE_URL = "https://releases.ubuntu.com/24.04.5/ubuntu-24.04.5-wsl-amd64.wsl"
IMAGE_SHA256 = "bb415d824822c4b878125729af451a5d18fb13d1cf5cbed9a7393ad64ac6039e"


def prepare():
    LAB.mkdir(exist_ok=True)
    for directory in ("seed", "reports", "downloads", "logs", "proxy", "tls"):
        (LAB / directory).mkdir(exist_ok=True)
    if not (LAB / "local.env").exists():
        app_password = secrets.token_urlsafe(32)
        values = {"SHOP_DOMAIN": "localhost.localdomain", "ACME_EMAIL": "local@example.invalid",
                  "DJANGO_SECRET_KEY": secrets.token_urlsafe(64), "DJANGO_ALLOWED_HOSTS": "localhost,127.0.0.1,testserver",
                  "DJANGO_CSRF_TRUSTED_ORIGINS": "https://localhost:8445", "POSTGRES_USER": "dayform_admin", "POSTGRES_DB": "dayform_admin",
                  "POSTGRES_PASSWORD": secrets.token_urlsafe(32), "APP_DATABASE_PASSWORD": app_password,
                  "DATABASE_URL": f"postgres://dayform:{app_password}@postgres:5432/dayform", "PRODUCTION_REHEARSAL": "1",
                  "STOREFRONT_CHECKOUT_MODE": "demo", "PAYPAL_ENVIRONMENT": "sandbox", "PAYPAL_CLIENT_ID": "", "PAYPAL_CLIENT_SECRET": "",
                  "STOREFRONT_EMAIL_MODE": "local", "RESTIC_REPOSITORY": "/repository", "RESTIC_PASSWORD": secrets.token_urlsafe(48),
                  "BACKUP_INTERVAL_SECONDS": "86400"}
        (LAB / "local.env").write_text("\n".join(f"{k}={v}" for k, v in values.items())+"\n", encoding="utf-8", newline="\n")
    from dotenv import dotenv_values
    values = dotenv_values(LAB / "local.env")
    os.environ.update({k: v for k, v in values.items() if v is not None})
    target = render(False, LAB / "proxy")
    static = yaml.safe_load((target / "traefik.yml").read_text())
    static.pop("certificatesResolvers", None)
    static["entryPoints"]["web"]["http"]["redirections"]["entryPoint"]["to"] = ":8445"
    dynamic = yaml.safe_load((target / "dynamic.yml").read_text())
    rule = "Host(`localhost`) || Host(`127.0.0.1`)"
    dynamic["http"]["routers"]["web-secure-router"]["rule"] = rule
    dynamic["http"]["routers"]["web-media-router"]["rule"] = f"({rule}) && PathPrefix(`/media/`)"
    for router in dynamic["http"]["routers"].values():
        router["tls"] = {}
    dynamic["tls"] = {"certificates": [{"certFile": "/etc/traefik/lab-tls/server.pem", "keyFile": "/etc/traefik/lab-tls/server.key"}]}
    (target / "traefik.yml").write_text(yaml.safe_dump(static, sort_keys=False), encoding="utf-8")
    (target / "dynamic.yml").write_text(yaml.safe_dump(dynamic, sort_keys=False), encoding="utf-8")
    if not (LAB / "tls/server.pem").exists():
        certificates(LAB / "tls")
    # Copy only the previously verified offline fixture and media, never a live
    # database or any .env file into the Docker build context.
    source = ROOT / ".runtime/source.json"
    if source.exists() and not (LAB / "seed/business.json").exists():
        shutil.copy2(source, LAB / "seed/business.json")
        shutil.copytree(APP / "data/media", LAB / "seed/media", dirs_exist_ok=True)
    write_json(REPORTS / "prepared.json", {"compose_base": "deploy/compose.yml", "override": "deploy/compose.local.yml",
               "private_inputs": str(LAB), "local_ports": [8005,8445], "external_services_disabled": True, "docker_started": False})
    print("Linux lab inputs prepared: separate project/volumes, loopback ports, no payment or external mail.")


def download():
    target = LAB / "downloads/ubuntu-24.04.5-amd64.wsl"
    if not target.exists():
        client = requests.Session(); client.trust_env = False
        response = client.get(IMAGE_URL, stream=True, timeout=(30,90)); response.raise_for_status()
        part = target.with_suffix(".part")
        size = 0
        with part.open("wb") as file:
            for data in response.iter_content(1024*1024):
                file.write(data); size += len(data)
                if size % (32*1024*1024) == 0:
                    print(f"Ubuntu image: {size//1024//1024} MiB", flush=True)
        part.replace(target)
    digest = hashlib.file_digest(target.open("rb"), "sha256").hexdigest()
    assert digest == IMAGE_SHA256, "Official Ubuntu image checksum differs"
    write_json(REPORTS / "ubuntu-image.json", {"source": IMAGE_URL, "manifest": "https://raw.githubusercontent.com/microsoft/WSL/master/distributions/DistributionInfo.json",
               "sha256": digest, "publisher_checksum_verified": True, "installed": False})
    print("Official Ubuntu WSL image checksum verified.")


def download_wsl():
    url = "https://github.com/microsoft/WSL/releases/download/3.0.5/wsl.3.0.5.0.x64.msi"
    expected = "2313efc5873e3f8552f42e77f950fabd913c0289078fa89d2100f3421a525eaa"
    target = LAB / "downloads/wsl.3.0.5.0.x64.msi"
    if not target.exists():
        client = requests.Session(); client.trust_env = False
        response = client.get(url, stream=True, timeout=(30,90)); response.raise_for_status()
        part = target.with_suffix(".part")
        size = 0
        with part.open("wb") as file:
            for data in response.iter_content(1024*1024):
                file.write(data); size += len(data)
                if size % (32*1024*1024) == 0:
                    print(f"Microsoft WSL package: {size//1024//1024} MiB", flush=True)
        part.replace(target)
    with target.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    assert digest == expected, "Microsoft WSL publisher checksum differs"
    write_json(REPORTS / "wsl-package.json", {"url": url, "sha256": digest, "publisher_checksum_verified": True, "installed": False})
    print("Microsoft WSL MSI publisher checksum verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--download-image", action="store_true")
    parser.add_argument("--download-wsl", action="store_true")
    args = parser.parse_args()
    prepare()
    if args.download_image:
        download()
    if args.download_wsl:
        download_wsl()
