"""Fetch official, pinned rehearsal tools and retain upstream deployment sources."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile

import requests

ROOT = Path(__file__).resolve().parent
TOOLS = ROOT / ".runtime/tools"
TOOLS.mkdir(parents=True, exist_ok=True)
env = {key: value for key, value in os.environ.items() if "proxy" not in key.lower()}
subprocess.run([sys.executable, "-m", "pip", "install", "django-environ==0.12.0", "whitenoise==6.11.0", "psycopg[binary]==3.2.13", "sentry-sdk==2.55.0", "PyYAML==6.0.3", "cryptography==46.0.3", "psutil==7.1.3", "gunicorn==23.0.0"], env=env, check=True)
session = requests.Session(); session.trust_env = False
records = []


def fetch(url):
    response = session.get(url, timeout=90)
    response.raise_for_status()
    return response.content


def install(name, url, checksum_url=None, checksum_name=None):
    archive = TOOLS / (name + ".zip")
    if not archive.exists():
        print("Downloading " + name, flush=True)
        response = session.get(url, stream=True, timeout=90); response.raise_for_status()
        temporary = archive.with_suffix(".part")
        size = 0
        with temporary.open("wb") as output:
            for chunk in response.iter_content(1024 * 1024):
                output.write(chunk); size += len(chunk)
                if size and size % (32 * 1024 * 1024) == 0:
                    print(f"{name}: {size // (1024 * 1024)} MiB", flush=True)
        temporary.replace(archive)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    verified = False
    if checksum_url:
        text = fetch(checksum_url).decode().strip()
        line = next((line for line in text.splitlines() if checksum_name and checksum_name in line), text.splitlines()[0])
        expected = re.search(r"\b[0-9a-fA-F]{64}\b", line)
        assert expected and digest.lower() == expected.group(0).lower(), f"Checksum mismatch: {name}"
        verified = True
    target = TOOLS / name
    target.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive) as package:
        for member in package.infolist():
            path = (target / member.filename).resolve()
            if target.resolve() not in path.parents and path != target.resolve():
                raise ValueError("Unsafe archive member")
            if name.startswith("postgres") and not member.filename.startswith(("pgsql/bin/", "pgsql/lib/", "pgsql/share/")):
                continue
            package.extract(member, target)
    records.append({"name": name, "url": url, "sha256": digest, "publisher_sha256_verified": verified})


install("postgres-17.12", "https://get.enterprisedb.com/postgresql/postgresql-17.12-2-windows-x64-binaries.zip", "https://get.enterprisedb.com/postgresql/postgresql-17.12-2-windows-x64-binaries.zip.sha256")
install("restic-0.20.0", "https://github.com/restic/restic/releases/download/v0.20.0/restic_0.20.0_windows_amd64.zip", "https://github.com/restic/restic/releases/download/v0.20.0/SHA256SUMS", "restic_0.20.0_windows_amd64.zip")
install("traefik-3.8.0", "https://github.com/traefik/traefik/releases/download/v3.8.0/traefik_v3.8.0_windows_amd64.zip", "https://github.com/traefik/traefik/releases/download/v3.8.0/traefik_v3.8.0_checksums.txt", "traefik_v3.8.0_windows_amd64.zip")
install("nginx-1.30.8", "https://nginx.org/download/nginx-1.30.8.zip")

# Preserve versioned upstream source rather than fetching mutable examples at
# every deployment. No third-party application/authentication model is applied.
commit = "45baa3dc901c81fc9981e1759be74c4df6f65345"
assert re.fullmatch(r"[a-f0-9]{40}", commit)
archive = zipfile.ZipFile(io.BytesIO(fetch(f"https://codeload.github.com/cookiecutter/cookiecutter-django/zip/{commit}")))
vendor = ROOT / "vendor/cookiecutter-django"
vendor.mkdir(parents=True, exist_ok=True)
selected = []
prefix = "{{cookiecutter.project_slug}}/"
for member in archive.infolist():
    relative = member.filename.split("/", 1)[-1]
    wanted = relative == "LICENSE" or (relative.startswith(prefix) and (relative[len(prefix):] in {"docker-compose.production.yml", "config/settings/production.py"} or relative[len(prefix):].startswith(("compose/production/django/", "compose/production/postgres/", "compose/production/traefik/", "compose/production/nginx/"))))
    if wanted and not member.is_dir():
        content = archive.read(member)
        path = vendor / relative.replace(prefix, "template/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        selected.append({"path": str(path.relative_to(ROOT)), "sha256": hashlib.sha256(content).hexdigest()})
(vendor / "SOURCE.json").write_text(json.dumps({"repository": "https://github.com/cookiecutter/cookiecutter-django", "commit": commit, "files": selected}, indent=2), encoding="utf-8")
(TOOLS / "install.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
print(json.dumps({"tools": len(records), "upstream_files": len(selected), "cookiecutter_commit": commit}), flush=True)
