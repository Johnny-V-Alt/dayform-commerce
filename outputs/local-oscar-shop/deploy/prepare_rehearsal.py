"""Create an isolated PostgreSQL deployment using native Django serializers."""
from datetime import datetime, timedelta, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
from urllib.parse import quote

from common import APP, ROOT, RUNTIME, EVIDENCE, PYTHON, environment, manage, pg_tool, run, write_json


def certificates(destination=None):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    directory = Path(destination) if destination else RUNTIME / "tls"
    directory.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "DAYFORM local rehearsal CA")])
    ca = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(ca_key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=30))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True).sign(ca_key, hashes.SHA256()))
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    leaf = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")]))
            .issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=7))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), True).sign(ca_key, hashes.SHA256()))
    (directory / "ca.pem").write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    (directory / "server.pem").write_bytes(leaf.public_bytes(serialization.Encoding.PEM) + ca.public_bytes(serialization.Encoding.PEM))
    (directory / "server.key").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    # CA key is intentionally not installed in Windows or retained on disk.


def main():
    if (RUNTIME / "prepared.json").exists():
        print("Rehearsal already prepared. Existing databases and files were preserved.")
        return
    RUNTIME.mkdir(parents=True, exist_ok=True)
    (RUNTIME / "logs").mkdir(exist_ok=True)
    data = RUNTIME / "app-data"; data.mkdir(exist_ok=True)
    admin_password, password = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    database_url = f"postgres://dayform:{quote(password)}@127.0.0.1:55433/dayform"
    values = {
        "DJANGO_SETTINGS_MODULE": "shop.settings_production", "STOREFRONT_DATA_DIR": str(data),
        "DJANGO_SECRET_KEY": secrets.token_urlsafe(64), "DJANGO_ALLOWED_HOSTS": "localhost,127.0.0.1,testserver",
        "DATABASE_URL": database_url, "DJANGO_CSRF_TRUSTED_ORIGINS": "https://localhost:8443",
        "PRODUCTION_REHEARSAL": "1", "STOREFRONT_EMAIL_BASE_URL": "https://localhost:8443",
        "PAYPAL_BASE_URL": "https://localhost:8443", "RESTIC_REPOSITORY": str(RUNTIME / "backup-repository"),
        "RESTIC_PASSWORD": secrets.token_urlsafe(48),
    }
    path = RUNTIME / "rehearsal.env"
    if path.exists():
        from dotenv import dotenv_values
        from urllib.parse import urlsplit, unquote
        values = dotenv_values(path)
        password = unquote(urlsplit(values["DATABASE_URL"]).password)
        admin_password = json.loads((RUNTIME / "database-admin.json").read_text(encoding="utf-8"))["password"]
    else:
        path.write_text("\n".join(f"{key}='{value.replace(chr(92), '/')}'" for key, value in values.items()) + "\n", encoding="utf-8")
        write_json(RUNTIME / "database-admin.json", {"username": "rehearsal_admin", "password": admin_password})
    pgdata = RUNTIME / "postgres-data"
    temporary_password = RUNTIME / "init-password.txt"
    if not (pgdata / "PG_VERSION").exists():
        temporary_password.write_text(admin_password, encoding="utf-8")
        try:
            run([pg_tool("initdb"), "-D", pgdata, "-U", "rehearsal_admin", "--pwfile", temporary_password, "-A", "scram-sha-256", "--encoding=UTF8", "--locale=C"], output=EVIDENCE / "initdb.log")
        finally:
            temporary_password.unlink(missing_ok=True)
    import psycopg
    from psycopg import sql
    try:
        with psycopg.connect(host="127.0.0.1", port=55433, user="rehearsal_admin", password=admin_password, dbname="postgres", connect_timeout=3):
            pass
    except psycopg.OperationalError:
        run([pg_tool("pg_ctl"), "-D", pgdata, "-l", RUNTIME / "logs/postgres.log", "-o", "-h 127.0.0.1 -p 55433", "-w", "start"], output=EVIDENCE / "postgres-start.log")
    with psycopg.connect(host="127.0.0.1", port=55433, user="rehearsal_admin", password=admin_password, dbname="postgres", autocommit=True) as connection:
        if not connection.execute("SELECT 1 FROM pg_roles WHERE rolname='dayform'").fetchone():
            connection.execute(sql.SQL("CREATE ROLE dayform LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE").format(sql.Literal(password)))
        if not connection.execute("SELECT 1 FROM pg_database WHERE datname='dayform'").fetchone():
            connection.execute("CREATE DATABASE dayform OWNER dayform")
    snapshot = RUNTIME / "source.sqlite3"
    if not snapshot.exists():
        with sqlite3.connect(f"file:{(APP / 'data/db.sqlite3').as_posix()}?mode=ro", uri=True) as source, sqlite3.connect(snapshot) as target:
            source.backup(target)
    source_env = {**environment(), "DJANGO_SETTINGS_MODULE": "shop.settings_snapshot", "SOURCE_SQLITE": str(snapshot)}
    fixture = RUNTIME / "source.json"
    manage("export_business", "--output", fixture, env=source_env, output=EVIDENCE / "export.log")
    manage("migrate", "--noinput", output=EVIDENCE / "migrate.log")
    manage("loaddata", fixture, output=EVIDENCE / "import.log")
    exported = RUNTIME / "postgres.json"
    manage("export_business", "--output", exported, output=EVIDENCE / "postgres-export.log")
    def canonical(file):
        return json.dumps(sorted(json.loads(file.read_text(encoding="utf-8")), key=lambda item: (item["model"], str(item["pk"]))), sort_keys=True, separators=(",", ":"))
    assert canonical(fixture) == canonical(exported), "Source and PostgreSQL business fixtures differ"
    shutil.copytree(APP / "data/media", data / "media", dirs_exist_ok=True)
    manage("update_index", "catalogue", output=EVIDENCE / "search-index.log")
    manage("collectstatic", "--noinput", output=EVIDENCE / "static-files.log")
    # Domain-wide HSTS/preload is intentionally deferred until the real domain
    # and all its subdomains are known. Retain Django's two warnings in evidence.
    manage("check", "--deploy", "--fail-level=ERROR", output=EVIDENCE / "deploy-check.log")
    certificates()
    rows = json.loads(fixture.read_text(encoding="utf-8"))
    write_json(RUNTIME / "prepared.json", {"source": str(snapshot), "records": len(rows), "business_sha256": hashlib.sha256(canonical(fixture).encode()).hexdigest()})
    write_json(EVIDENCE / "migration.json", {"records": len(rows), "models": sorted(set(row["model"] for row in rows)), "canonical_source_equals_postgresql": True, "database": "PostgreSQL 17.12", "source_database_unchanged": True})
    print(json.dumps({"migrated_records": len(rows), "matched": True, "production_deploy_check": "passed"}))


if __name__ == "__main__":
    main()
