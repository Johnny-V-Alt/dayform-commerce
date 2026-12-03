"""Validate with official Compose CLI, without installing a Docker engine."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import requests
from common import ROOT, RUNTIME, EVIDENCE, run, write_json
from render_proxy import render

client = requests.Session()
client.trust_env = False
version = "v5.7.1"
base = f"https://github.com/docker/compose/releases/download/{version}/docker-compose-windows-x86_64.exe"
asset = {"browser_download_url": base}
checksum = {"browser_download_url": base + ".sha256"}
target = RUNTIME / "tools" / f"docker-compose-{version}.exe"
if not target.exists():
    response = client.get(asset["browser_download_url"], timeout=90)
    response.raise_for_status()
    target.write_bytes(response.content)
check = client.get(checksum["browser_download_url"], timeout=30)
check.raise_for_status()
expected = check.text.split()[0]
digest = hashlib.sha256(target.read_bytes()).hexdigest()
assert digest == expected
write_json(EVIDENCE / "compose-cli.json", {"version": version, "url": asset["browser_download_url"], "sha256": digest, "publisher_checksum_match": True})
run([target, "--env-file", ROOT / "production.env.example", "-f", ROOT / "compose.yml", "--profile", "tools", "config", "--quiet", "--no-env-resolution"], output=EVIDENCE / "compose-config.log")
os.environ.update(SHOP_DOMAIN="shop.example.com", ACME_EMAIL="owner@example.com")
render(False, RUNTIME / "production-config-check")
bash = Path("C:/Program Files/Git/bin/bash.exe")
checked = []
if bash.exists():
    for file in (ROOT / "linux").rglob("*"):
        if file.is_file() and (file.suffix == ".sh" or file.name in {"start", "entrypoint", "backup"}):
            run([bash, "-n", file], output=EVIDENCE / "bash-syntax.log")
            checked.append(str(file.relative_to(ROOT)))
images = []
for repo, tag in [("library/python", "3.11-slim-bookworm"), ("library/postgres", "17.12-bookworm"), ("library/nginx", "1.30.8-alpine"), ("library/traefik", "v3.8.0"), ("restic/restic", "0.20.0")]:
    token = client.get("https://auth.docker.io/token", params={"service": "registry.docker.io", "scope": f"repository:{repo}:pull"}, timeout=30)
    token.raise_for_status()
    response = client.head(f"https://registry-1.docker.io/v2/{repo}/manifests/{tag}", headers={"Authorization": "Bearer " + token.json()["token"], "Accept": "application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json"}, timeout=30)
    response.raise_for_status()
    images.append({"image": f"{repo}:{tag}", "digest": response.headers.get("Docker-Content-Digest")})
report = {"compose_cli_config_passed": True, "compose_version": version, "shell_files_checked": checked, "image_manifests": images,
          "production_proxy_rendered": True, "docker_engine_available": False, "container_build_or_start_verified": False}
write_json(EVIDENCE / "scaffold.json", report)
print(json.dumps(report))
