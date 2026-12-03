"""Private state and environment for the PayPal integration instance."""
from pathlib import Path
import os
from dotenv import dotenv_values
from common import APP, ROOT, RUNTIME, PYTHON, pg_tool, run, write_json

STAGE = ROOT / ".staging"
REPORTS = APP / "evidence/staging"
REPORTS.mkdir(parents=True, exist_ok=True)
PAYPAL_KEYS = ("PAYPAL_CLIENT_ID", "PAYPAL_CLIENT_SECRET", "PAYPAL_WEBHOOK_ID", "PAYPAL_MERCHANT_ID")


def stage_environment(database=None):
    values = dotenv_values(STAGE / "staging.env")
    credentials = dotenv_values(STAGE / "paypal.env")
    result = {**os.environ, **{k: v for k, v in values.items() if v is not None}}
    # Never inherit a live account, SMTP, carrier or monitoring credentials.
    result.update({key: credentials.get(key) or "" for key in PAYPAL_KEYS})
    if credentials.get("PAYPAL_ENVIRONMENT", "sandbox") != "sandbox":
        raise RuntimeError("Live PayPal credentials are not allowed in this instance.")
    result.update(PAYPAL_ENVIRONMENT="sandbox", PRODUCTION_REHEARSAL="0", SENTRY_DSN="", EASYPOST_API_KEY="",
                  HEALTHCHECKS_EMAIL_URL="", HEALTHCHECKS_PAYPAL_URL="", HEALTHCHECKS_BACKUP_URL="",
                  STOREFRONT_SMTP_HOST="", STOREFRONT_SMTP_PASSWORD="", STOREFRONT_EMAIL_MODE="local",
                  REHEARSAL_PORT="8201", PYTHONUTF8="1", PYTHONUNBUFFERED="1")
    if database:
        from urllib.parse import urlsplit, urlunsplit
        url = urlsplit(result["DATABASE_URL"])
        result["DATABASE_URL"] = urlunsplit(url._replace(path="/" + database))
        if database.startswith("dayform_stage_qa_"):
            data = STAGE / "qa" / database
            data.mkdir(parents=True, exist_ok=True)
            result["STOREFRONT_DATA_DIR"] = str(data)
    return result


def manage_stage(*arguments, database=None, output=None):
    return run([PYTHON, "-X", "utf8", APP / "manage.py", *arguments], env=stage_environment(database), output=output)
