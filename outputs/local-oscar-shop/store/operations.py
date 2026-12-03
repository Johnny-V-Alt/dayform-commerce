"""Minimal health and monitoring adapters; no order/customer data is emitted."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
import requests


def scrub_sentry(event, hint):
    for key in ("request", "user", "breadcrumbs", "extra", "contexts"):
        event.pop(key, None)
    # Provider/database error strings and formatted log parameters can contain
    # addresses, tokens or row contents even when default PII collection is off.
    if "logentry" in event:
        event["logentry"] = {"message": "Production error; details retained in restricted server logs."}
    if "message" in event:
        event["message"] = "Production error; details retained in restricted server logs."
    for exception in event.get("exception", {}).get("values", []):
        exception["value"] = "Details retained in restricted server logs."
        for frame in exception.get("stacktrace", {}).get("frames", []):
            frame.pop("vars", None)
    return event


def report_health(component, success=True):
    # Healthchecks Ping API convention. A configured endpoint is required;
    # absence remains visible as unconfigured, never reported as verified.
    variable = {"email": "HEALTHCHECKS_EMAIL_URL", "paypal": "HEALTHCHECKS_PAYPAL_URL", "backup": "HEALTHCHECKS_BACKUP_URL"}[component]
    url = os.environ.get(variable)
    if not url:
        return
    try:
        requests.get(url.rstrip("/") + ("" if success else "/fail"), timeout=5).raise_for_status()
    except requests.RequestException:
        import logging
        logging.getLogger(__name__).warning("Monitoring ping failed for %s", component)


def heartbeat(component, success=True):
    directory = Path(settings.DATA_DIR)
    temporary = directory / f"{component}-health.{os.getpid()}.tmp"
    temporary.write_text(json.dumps({"checked_at": datetime.now(timezone.utc).isoformat(), "healthy": success}), encoding="utf-8")
    temporary.replace(directory / f"{component}-health.json")
    report_health(component, success)


@never_cache
def live(request):
    return JsonResponse({"status": "ok"})


@never_cache
def ready(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            assert cursor.fetchone()[0] == 1
        for component in ("email", "paypal"):
            data = json.loads((Path(settings.DATA_DIR) / f"{component}-health.json").read_text(encoding="utf-8"))
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(data["checked_at"])).total_seconds()
            assert data["healthy"] and 0 <= age < 100
    except Exception:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})
