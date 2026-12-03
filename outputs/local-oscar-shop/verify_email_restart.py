"""A synthetic local-only pending message used to prove restart recovery."""
import argparse
from datetime import timedelta
import json
import os
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "shop.settings")
import django
django.setup()
from django.core.mail import EmailMessage
from django.db import transaction
from django.utils import timezone
from post_office.models import Email, STATUS
from store.email_backend import QueuedEmailBackend

parser = argparse.ArgumentParser()
parser.add_argument("stage", choices=["prepare", "release", "check"])
args = parser.parse_args()
path = Path("evidence/email/pending-restart.json")
if args.stage == "prepare":
    if path.exists():
        raise SystemExit("Restart probe already exists; do not create another.")
    with transaction.atomic():
        backend = QueuedEmailBackend(mode="local")
        backend.send_messages([EmailMessage("[LOCAL TEST] Pending mail restart acceptance", "Synthetic local-only message. No customer or financial action.", "demo@example.test", ["restart-probe@example.test"])])
        email = backend.emails[0]
        email.scheduled_time = timezone.now() + timedelta(hours=1)
        email.save(update_fields=["scheduled_time"])
    record = {"email_id": email.pk, "message_id": email.message_id, "backend": email.backend_alias, "checks": ["Synthetic message committed to the native queue with a future schedule before shutdown"]}
else:
    record = json.loads(path.read_text(encoding="utf-8"))
    email = Email.objects.get(pk=record["email_id"])
    assert email.message_id == record["message_id"] and email.backend_alias == "local"
    if args.stage == "release":
        assert email.status == STATUS.queued and email.scheduled_time > timezone.now()
        record["checks"].append("Fresh process after service shutdown still finds the same pending message and original ID")
        email.scheduled_time = timezone.now()
        email.save(update_fields=["scheduled_time"])
    else:
        import requests
        assert email.status == STATUS.sent and email.logs.count() == 1
        session = requests.Session(); session.trust_env = False
        inbox = session.get("http://127.0.0.1:8025/api/v1/messages?limit=1000", timeout=10).json()["messages"]
        assert len([item for item in inbox if item["MessageID"].strip("<>") == email.message_id.strip("<>")]) == 1
        record["checks"].append("Restarted worker delivered the pending message once to the actual persistent Mailpit inbox")
path.write_text(json.dumps(record, indent=2), encoding="utf-8")
print(json.dumps({"stage": args.stage, "passed": len(record["checks"]), "email_id": record["email_id"]}))
