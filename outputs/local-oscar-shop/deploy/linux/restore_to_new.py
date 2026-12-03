"""Restore encrypted backup to a fresh DB and recovery volume; never DROP."""
from datetime import datetime, timezone
import gzip
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys

snapshot = sys.argv[1] if len(sys.argv) > 1 else "latest"
name = "dayform_restore_" + secrets.token_hex(6)
destination = Path("/recovery") / name
destination.mkdir(parents=True, exist_ok=False)
subprocess.run(["restic", "restore", snapshot, "--target", str(destination / "files")], check=True)
dumps = list((destination / "files").rglob("backup_*.sql.gz"))
if len(dumps) != 1:
    raise RuntimeError("Expected one database dump; no database created")
stage = dumps[0].parent
env = {**os.environ, "PGHOST": os.environ["POSTGRES_HOST"], "PGPORT": os.environ["POSTGRES_PORT"],
       "PGUSER": os.environ["POSTGRES_USER"], "PGPASSWORD": os.environ["POSTGRES_PASSWORD"]}
subprocess.run(["createdb", "--owner", "dayform", name], env=env, check=True)
env.update(PGUSER="dayform", PGPASSWORD=os.environ["APP_DATABASE_PASSWORD"])
with gzip.open(dumps[0], "rb") as dump:
    # Avoid placing any connection secret in argv or command output.
    process = subprocess.Popen(["psql", "--no-psqlrc", "--set", "ON_ERROR_STOP=1", "--dbname", name], env=env, stdin=subprocess.PIPE)
    try:
        shutil.copyfileobj(dump, process.stdin)
    finally:
        process.stdin.close()
    if process.wait() != 0:
        raise RuntimeError("Restore failed; original database was not touched")
shutil.copytree(stage / "media", destination / "media")
receipt = {"database": name, "media_directory": str(destination / "media"), "snapshot": snapshot,
           "original_database_preserved": True, "created_at": datetime.now(timezone.utc).isoformat()}
(destination / "restore.json").write_text(json.dumps(receipt, indent=2))
print(json.dumps(receipt))
print("Verify this database and media before changing DATABASE_URL or the application data mount.")
