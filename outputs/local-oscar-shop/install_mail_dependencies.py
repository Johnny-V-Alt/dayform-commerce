"""Install registry dependencies and a checksum-verified official Mailpit build."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

import requests

ROOT = Path(__file__).resolve().parents[2] / "work"
env = {key: value for key, value in os.environ.items() if "proxy" not in key.lower()}
subprocess.run([sys.executable, "-m", "pip", "install", "django-post_office==3.12.0"], env=env, check=True)
session = requests.Session()
session.trust_env = False
release = session.get("https://api.github.com/repos/axllent/mailpit/releases/latest", timeout=30)
if release.status_code == 403:
    # Version and digest independently checked against the official expanded
    # release assets page. Avoid retrying a rate-limited public API.
    data = {"tag_name": "v1.34.0", "assets": [{"name": "mailpit-windows-amd64.zip", "browser_download_url": "https://github.com/axllent/mailpit/releases/download/v1.34.0/mailpit-windows-amd64.zip", "digest": "sha256:8f080d41374bf22686606374a0a483c8563c1bf29ae078179792392ff8c911d7"}]}
else:
    release.raise_for_status()
    data = release.json()
asset = next(item for item in data["assets"] if item["name"] == "mailpit-windows-amd64.zip")
url = asset["browser_download_url"]
assert url.startswith("https://github.com/axllent/mailpit/releases/download/")
archive = session.get(url, timeout=90)
archive.raise_for_status()
digest = hashlib.sha256(archive.content).hexdigest()
expected = asset.get("digest", "")
if not expected:
    checksum = next(item for item in data["assets"] if "checksum" in item["name"].lower())
    response = session.get(checksum["browser_download_url"], timeout=30)
    response.raise_for_status()
    expected = "sha256:" + next(line.split()[0] for line in response.text.splitlines() if line.rstrip().endswith(asset["name"]))
assert expected == "sha256:" + digest, "Mailpit archive checksum does not match the official release"
target = ROOT / "tools/mailpit"
target.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(io.BytesIO(archive.content)) as package:
    for member in package.infolist():
        name = Path(member.filename).name
        if name.lower() in {"mailpit.exe", "license", "license.txt"}:
            (target / name).write_bytes(package.read(member))
assert (target / "mailpit.exe").exists()
license_response = session.get(f"https://raw.githubusercontent.com/axllent/mailpit/{data['tag_name']}/LICENSE", timeout=30)
license_response.raise_for_status()
(target / "LICENSE.txt").write_text(license_response.text, encoding="utf-8")
record = {"repository": "https://github.com/axllent/mailpit", "version": data["tag_name"], "url": url, "sha256": digest, "executable": str(target / "mailpit.exe")}
(target / "install.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
print(json.dumps(record))
