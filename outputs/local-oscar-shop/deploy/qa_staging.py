"""Reuse the existing fulfilment acceptance in an isolated real PostgreSQL DB."""
import argparse
import json
import os
from pathlib import Path
import runpy
import secrets
import shutil
import sys
from unittest.mock import patch
from urllib.parse import urlsplit, unquote
import psycopg
from psycopg import sql
from common import APP, ROOT, PYTHON, pg_tool, run, write_json
from staging_common import STAGE, REPORTS, stage_environment


def pg_env(env):
    url = urlsplit(env["DATABASE_URL"])
    return {**env, "PGHOST": url.hostname, "PGPORT": str(url.port), "PGUSER": unquote(url.username),
            "PGPASSWORD": unquote(url.password), "PGDATABASE": url.path.lstrip("/")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "seed", "check", "email"])
    args = parser.parse_args()
    receipt = STAGE / "latest-qa.json"
    if args.action == "prepare":
        name = "dayform_stage_qa_" + secrets.token_hex(4)
        env = stage_environment(name)
        data = Path(env["STOREFRONT_DATA_DIR"])
        shutil.copytree(STAGE / "app-data/media", data / "media", dirs_exist_ok=True)
        dump = data / "database.dump"
        run([pg_tool("pg_dump"), "--format=custom", "--no-owner", "--no-acl", "--file", dump], env=pg_env(stage_environment()), output=REPORTS / "qa-dump.log")
        admin = json.loads((STAGE / "database-admin.json").read_text())
        with psycopg.connect(host="127.0.0.1", port=55434, user=admin["username"], password=admin["password"], dbname="postgres", autocommit=True) as connection:
            connection.execute(sql.SQL("CREATE DATABASE {} OWNER dayform_stage_app").format(sql.Identifier(name)))
        run([pg_tool("pg_restore"), "--exit-on-error", "--no-owner", "--no-acl", "--dbname", name, dump], env=pg_env(env), output=REPORTS / "qa-restore.log")
        run([PYTHON, APP / "manage.py", "collectstatic", "--noinput"], env=env, output=REPORTS / "qa-static.log")
        write_json(receipt, {"database": name, "data": str(data), "external_paypal_responses": "MOCKED", "source_database_preserved": True})
        print("Created an isolated PostgreSQL QA copy; no mocked records are written to the integration database.")
        return
    metadata = json.loads(receipt.read_text())
    env = stage_environment(metadata["database"])
    env["STAGING_OFFLINE_QA"] = "1"
    os.environ.update(env)
    sys.path.insert(0, str(APP))
    # Even a missed mock cannot contact a payment API during offline acceptance.
    with patch("requests.sessions.Session.request", side_effect=AssertionError("External HTTP is disabled in offline QA")):
        if args.action == "email":
            import django
            django.setup()
            from django.core.management import call_command
            from post_office.models import Email, STATUS
            call_command("run_email_worker", once=True)
            assert Email.objects.exists() and not Email.objects.exclude(status=STATUS.sent).exists()
            write_json(REPORTS / "qa-email.json", {"sent_to_local_files": Email.objects.count(), "external_smtp_used": False, "database": metadata["database"]})
        else:
            report = Path(metadata["data"]) / "workflow.json"
            if args.action == "seed" and report.exists():
                raise RuntimeError("QA already seeded. Use check or prepare a new QA database.")
            sys.argv = [str(APP / "verify_fulfilment.py"), args.action, "--configured-database", "--sku", "SANDBOX-NOTE", "--report", str(report)]
            runpy.run_path(str(APP / "verify_fulfilment.py"), run_name="__main__")
            shutil.copy2(report, REPORTS / "qa-workflow.json")


if __name__ == "__main__":
    main()
