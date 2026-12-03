"""Native pg_dump/pg_restore + restic; restore always creates a NEW database."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import time
from urllib.parse import urlsplit, unquote

from common import ROOT, RUNTIME, EVIDENCE, environment, manage, pg_tool, restic_tool, run, write_json


def hashes(directory):
    directory = Path(directory)
    return {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(directory.rglob("*")) if p.is_file()}


def canonical(path):
    return sorted(json.loads(Path(path).read_text(encoding="utf-8")), key=lambda row: (row["model"], str(row["pk"])))


def pg_environment(env):
    url = urlsplit(env["DATABASE_URL"])
    return {**env, "PGHOST": url.hostname, "PGPORT": str(url.port or 5432), "PGUSER": unquote(url.username),
            "PGPASSWORD": unquote(url.password), "PGDATABASE": url.path.lstrip("/")}


@contextmanager
def paused():
    request = RUNTIME / "pause.request"
    import psutil
    try:
        with request.open("x", encoding="utf-8") as file:
            json.dump({"pid": os.getpid(), "created": psutil.Process().create_time()}, file)
    except FileExistsError:
        raise RuntimeError("An existing maintenance pause is active") from None
    try:
        for _ in range(30):
            if (RUNTIME / "paused.json").exists():
                break
            time.sleep(1)
        else:
            raise RuntimeError("Supervisor did not acknowledge maintenance; no backup taken")
        yield
    finally:
        request.unlink(missing_ok=True)


def backup():
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    stage = RUNTIME / "backup-stage" / stamp
    stage.mkdir(parents=True)
    env = environment()
    with paused():
        run([pg_tool("pg_dump"), "--format=custom", "--no-owner", "--no-acl", "--file", stage / "database.dump"],
            env=pg_environment(env), output=EVIDENCE / "pg-dump.log")
        manage("export_business", "--output", stage / "business.json", output=EVIDENCE / "backup-export.log")
        shutil.copytree(RUNTIME / "app-data/media", stage / "media")
        shutil.copy2(RUNTIME / "rehearsal.env", stage / "rehearsal.env")
        shutil.copytree(RUNTIME / "tls", stage / "tls")
        write_json(stage / "manifest.json", {"created_at": stamp, "media": hashes(stage / "media"),
                    "database_sha256": hashlib.sha256((stage / "database.dump").read_bytes()).hexdigest()})
    repository = Path(env["RESTIC_REPOSITORY"])
    if not (repository / "config").exists():
        run([restic_tool(), "init"], env=env, output=EVIDENCE / "restic-init.log")
    result = run([restic_tool(), "backup", "--json", "--tag", "rehearsal", stage], env=env)
    summary = next(json.loads(line) for line in result.splitlines() if json.loads(line).get("message_type") == "summary")
    snapshot = summary["snapshot_id"]
    run([restic_tool(), "check", "--read-data"], env=env, output=EVIDENCE / "restic-check.log")
    receipt = {"snapshot": snapshot, "source": str(stage), "encrypted": True, "full_repository_check": True,
               "media_files": len(hashes(stage / "media")), "maintenance_pause": True}
    write_json(RUNTIME / "latest-backup.json", receipt)
    write_json(EVIDENCE / "backup.json", receipt)
    print(json.dumps(receipt))


def restore(snapshot=None):
    import psycopg
    from psycopg import sql
    receipt = json.loads((RUNTIME / "latest-backup.json").read_text(encoding="utf-8"))
    snapshot = snapshot or receipt["snapshot"]
    destination = RUNTIME / "restored" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + secrets.token_hex(3))
    destination.mkdir(parents=True)
    env = environment()
    # Restore the application subtree, not Windows' C:/Users ancestor ACLs.
    listing = run([restic_tool(), "ls", "--json", snapshot], env=env)
    nodes = [json.loads(line) for line in listing.splitlines() if line.strip()]
    node = next(item for item in nodes if item.get("path", "").endswith("/manifest.json"))
    subtree = node["path"].rsplit("/", 1)[0]
    run([restic_tool(), "restore", snapshot + ":" + subtree, "--target", destination], env=env, output=EVIDENCE / "restic-restore.log")
    manifests = list(destination.rglob("manifest.json"))
    if len(manifests) != 1:
        raise RuntimeError("Expected exactly one backup manifest")
    stage = manifests[0].parent
    manifest = json.loads(manifests[0].read_text(encoding="utf-8"))
    assert hashes(stage / "media") == manifest["media"], "Restored media checksums differ"
    assert hashlib.sha256((stage / "database.dump").read_bytes()).hexdigest() == manifest["database_sha256"]
    name = "dayform_restore_" + secrets.token_hex(6)
    admin = json.loads((RUNTIME / "database-admin.json").read_text(encoding="utf-8"))
    with psycopg.connect(host="127.0.0.1", port=55433, user=admin["username"], password=admin["password"], dbname="postgres", autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {} OWNER dayform").format(sql.Identifier(name)))
    restore_env = environment(name)
    run([pg_tool("pg_restore"), "--exit-on-error", "--no-owner", "--no-acl", "--dbname", name, stage / "database.dump"],
        env=pg_environment(restore_env), output=EVIDENCE / "pg-restore.log")
    exported = destination / "business-restored.json"
    manage("export_business", "--output", exported, env=restore_env, output=EVIDENCE / "restore-export.log")
    assert canonical(exported) == canonical(stage / "business.json"), "Restored business rows differ"
    report = {"snapshot": snapshot, "database": name, "restored_directory": str(stage), "media_sha256_match": True,
              "business_rows_exact_match": True, "records": len(canonical(exported)), "original_database_preserved": True}
    write_json(RUNTIME / "latest-restore.json", report)
    write_json(EVIDENCE / "restore.json", report)
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["backup", "restore"])
    parser.add_argument("--snapshot")
    args = parser.parse_args()
    backup() if args.action == "backup" else restore(args.snapshot)
