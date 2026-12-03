"""Schedule the upstream pg_dump script and original restic binary.

For a coordinated DB + uploads snapshot, run --once during maintenance with
web/email/paypal stopped. Daily online backups are not a cross-volume transaction.
"""
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request


def call(args):
    subprocess.run(args, check=True, timeout=3600)


def ping(success):
    url = os.environ.get("HEALTHCHECKS_BACKUP_URL")
    if url:
        try:
            urllib.request.urlopen(url.rstrip("/") + ("" if success else "/fail"), timeout=5).close()
        except Exception:
            print("Backup monitoring ping failed", flush=True)


def once():
    # All plaintext staging is confined to this container's private filesystem.
    stage = Path("/backups")
    stage.mkdir(exist_ok=True)
    for previous_dump in stage.glob("backup_*.sql.gz"):
        previous_dump.unlink()
    call(["/usr/local/bin/maintenance/backup"])
    if (stage / "media").exists():
        shutil.rmtree(stage / "media")
    shutil.copytree("/app-data/media", stage / "media")
    env = stage / "recovery.env"
    permitted = ("DJANGO_", "DATABASE_", "POSTGRES_", "APP_DATABASE_", "PAYPAL_", "STOREFRONT_", "EASYPOST_", "SENTRY_")
    env.write_text("\n".join(f"{k}={v}" for k, v in os.environ.items() if k.startswith(permitted)))
    env.chmod(0o600)
    # An incorrect password or inaccessible existing repository must fail.
    # Initialize a fresh local repository only when no config exists.
    repository = os.environ["RESTIC_REPOSITORY"]
    if repository.startswith("/") and not (Path(repository) / "config").exists():
        call(["restic", "init"])
    call(["restic", "backup", "--tag", "dayform-production", str(stage)])
    call(["restic", "check"])
    ping(True)
    print("Backup completed at", datetime.now(timezone.utc).isoformat(), flush=True)
    # Do not retain unencrypted SQL/media after a successful encrypted backup.
    for child in stage.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


while True:
    try:
        once()
    except Exception as error:
        print("Backup failed:", type(error).__name__, flush=True)
        ping(False)
        if "--once" in sys.argv:
            raise
    if "--once" in sys.argv:
        break
    time.sleep(max(300, int(os.environ.get("BACKUP_INTERVAL_SECONDS", "86400"))))
