"""Provision a separate PostgreSQL cluster; never import historical orders."""
import json
from pathlib import Path
import secrets
from urllib.parse import quote
import psycopg
from psycopg import sql
from common import APP, RUNTIME, pg_tool, run, write_json
from staging_common import STAGE, REPORTS, manage_stage
from prepare_rehearsal import certificates
from rehearsal import port_open


def main():
    STAGE.mkdir(exist_ok=True)
    (STAGE / "logs").mkdir(exist_ok=True)
    (STAGE / "app-data").mkdir(exist_ok=True)
    if not (STAGE / "staging.env").exists():
        password = secrets.token_urlsafe(32)
        values = {"DJANGO_SETTINGS_MODULE": "shop.settings_paypal_staging", "STOREFRONT_DATA_DIR": (STAGE / "app-data").as_posix(),
                  "DJANGO_SECRET_KEY": secrets.token_urlsafe(64), "DJANGO_ALLOWED_HOSTS": "localhost,127.0.0.1,testserver",
                  "DATABASE_URL": f"postgres://dayform_stage_app:{quote(password)}@127.0.0.1:55434/dayform_stage",
                  "DJANGO_CSRF_TRUSTED_ORIGINS": "https://localhost:8444", "PRODUCTION_REHEARSAL": "0"}
        (STAGE / "staging.env").write_text("\n".join(f"{k}='{v}'" for k, v in values.items()) + "\n", encoding="utf-8")
        write_json(STAGE / "database-admin.json", {"username": "stage_db_admin", "password": secrets.token_urlsafe(32)})
        write_json(STAGE / "admin-login.json", {"username": "stageadmin", "password": secrets.token_urlsafe(24)})
    if not (STAGE / "paypal.env").exists():
        (STAGE / "paypal.env").write_text("# PayPal Developer SANDBOX application only. Keep secrets on this computer.\nPAYPAL_ENVIRONMENT=sandbox\nPAYPAL_CLIENT_ID=\nPAYPAL_CLIENT_SECRET=\nPAYPAL_WEBHOOK_ID=\nPAYPAL_MERCHANT_ID=\n", encoding="utf-8")
    admin = json.loads((STAGE / "database-admin.json").read_text())
    pgdata = STAGE / "postgres-data"
    if not (pgdata / "PG_VERSION").exists():
        secret = STAGE / "init-password.txt"
        secret.write_text(admin["password"])
        try:
            run([pg_tool("initdb"), "-D", pgdata, "-U", admin["username"], "--pwfile", secret, "-A", "scram-sha-256", "--encoding=UTF8", "--locale=C"], output=REPORTS / "initdb.log")
        finally:
            secret.unlink(missing_ok=True)
    if not port_open(55434):
        run([pg_tool("pg_ctl"), "-D", pgdata, "-l", STAGE / "logs/postgres.log", "-o", "-h 127.0.0.1 -p 55434", "-w", "start"], output=REPORTS / "postgres-start.log")
    from staging_common import stage_environment
    from urllib.parse import urlsplit, unquote
    password = unquote(urlsplit(stage_environment()["DATABASE_URL"]).password)
    with psycopg.connect(host="127.0.0.1", port=55434, user=admin["username"], password=admin["password"], dbname="postgres", autocommit=True) as connection:
        if not connection.execute("SELECT 1 FROM pg_roles WHERE rolname='dayform_stage_app'").fetchone():
            connection.execute(sql.SQL("CREATE ROLE dayform_stage_app LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE").format(sql.Literal(password)))
        if not connection.execute("SELECT 1 FROM pg_database WHERE datname='dayform_stage'").fetchone():
            connection.execute("CREATE DATABASE dayform_stage OWNER dayform_stage_app")
    manage_stage("migrate", "--noinput", output=REPORTS / "migrate.log")
    if not (STAGE / "prepared.json").exists():
        manage_stage("seed_paypal_staging", "--credentials", STAGE / "admin-login.json", output=REPORTS / "seed.log")
        certificates(STAGE / "tls")
        write_json(STAGE / "prepared.json", {"database": "dayform_stage", "currency": "USD", "historical_orders_imported": False})
    manage_stage("collectstatic", "--noinput", output=REPORTS / "static.log")
    manage_stage("update_index", "catalogue", output=REPORTS / "search.log")
    manage_stage("check", output=REPORTS / "check.log")
    print("PayPal staging prepared: separate PostgreSQL, USD sample catalogue, sandbox only. Credentials remain private.")


if __name__ == "__main__":
    main()
