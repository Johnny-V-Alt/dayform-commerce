"""Real SQLite + SMTP/Mailpit acceptance; never contacts an external mailbox."""
import argparse
from collections import Counter
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from unittest.mock import patch

import requests
from bs4 import BeautifulSoup
from django.core.mail.backends.smtp import EmailBackend as SMTPBackend


class UnavailableSMTPBackend(SMTPBackend):
    """Fault injection via a real connection to an unused loopback port."""
    def __init__(self, *args, **kwargs):
        super().__init__(host="127.0.0.1", port=1, username="", password="", use_tls=False, use_ssl=False, timeout=1, **kwargs)


def main():
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["fail", "deliver", "snapshot", "check"])
    parser.add_argument("--database", type=Path)
    parser.add_argument("--workflow", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "shop.settings")
    from django.conf import settings
    normal = (root / "data/db.sqlite3").resolve()
    database = args.database.resolve() if args.database else normal
    if args.stage in {"fail", "deliver"} and database == normal:
        raise SystemExit("Fault injection and scheduled-time advancement require an isolated QA database.")
    settings.DATABASES["default"]["NAME"] = database
    if database != normal:
        settings.DATA_DIR = root / "data/email-qa-runtime"
        settings.DATA_DIR.mkdir(exist_ok=True)
    import django
    django.setup()
    from django.utils import timezone
    from oscar.apps.communication.utils import Dispatcher
    from oscar.apps.order.utils import OrderDispatcher
    from post_office import mail as native_mail
    from post_office.backends import EmailBackend
    from post_office.models import Email, STATUS
    from store.models import OrderNotification
    from store.email_worker import run_once
    from store.notifications import render_one
    workflow = json.loads(args.workflow.read_text(encoding="utf-8"))
    order_id = workflow["snapshot"]["order_id"]
    notices = OrderNotification.objects.filter(order_id=order_id).order_by("created_at")
    checks, calls = [], Counter()
    session = requests.Session()
    session.trust_env = False

    def check(condition, description):
        assert condition, description
        checks.append(description)

    def captured():
        response = session.get("http://127.0.0.1:8025/api/v1/messages?limit=1000", timeout=10)
        response.raise_for_status()
        return {item["MessageID"].strip("<>"): item for item in response.json()["messages"]}

    def projection():
        result = []
        for notice in notices.select_related("email"):
            email = notice.email
            result.append({"id": str(notice.pk), "event": notice.event_key, "code": notice.code,
                           "state": notice.state, "recipient": notice.recipient, "mode": notice.delivery_mode,
                           "email_id": email.pk if email else None, "message_id": email.message_id if email else None,
                           "status": email.status if email else None, "retries": email.number_of_retries if email else None,
                           "content_sha256": hashlib.sha256((email.subject + email.message + email.html_message).encode()).hexdigest() if email else None,
                           "logs": list(email.logs.order_by("date").values("status", "exception_type")) if email else []})
        return result

    expected = Counter(ORDER_PLACED=1, ORDER_DISPATCHED=2, RETURN_REQUESTED=1, RETURN_APPROVED=1, RETURN_RECEIVED=2)
    if workflow["snapshot"]["returns"][0]["refunds"]:
        expected.update(PAYMENT_RECEIVED=1, REFUND_COMPLETED=1)
    check(Counter(notices.values_list("code", flat=True)) == expected, "Each business event creates exactly one expected notification, including partial parcels/receipts")
    check(all(item.delivery_mode == "local" and item.payload["demo"] for item in notices), "Every acceptance notification is pinned to local-only delivery")

    if args.stage == "fail":
        if args.report.exists():
            raise SystemExit("Failure report exists; do not repeat fault injection.")
        with ExitStack() as stack:
            for owner, name in [(Dispatcher, "get_messages"), (OrderDispatcher, "dispatch_order_messages"), (EmailBackend, "send_messages"), (native_mail, "send_queued"), (Email, "dispatch")]:
                original = getattr(owner, name)
                def traced(*a, _name=name, _original=original, **kw):
                    calls[_name] += 1
                    return _original(*a, **kw)
                stack.enter_context(patch.object(owner, name, traced))
            for pk in list(notices.values_list("pk", flat=True)):
                render_one(pk)
            settings.POST_OFFICE = {**settings.POST_OFFICE, "BACKENDS": {"local": "verify_email.UnavailableSMTPBackend"}}
            check(not run_once()["busy"], "Isolated QA worker obtains the project delivery lock")
        emails = Email.objects.filter(order_notification__order_id=order_id)
        check(emails.count() == sum(expected.values()) and all(email.status == STATUS.requeued and email.number_of_retries == 1 and email.scheduled_time > timezone.now() for email in emails), "Real failed SMTP connections produce native retry records and future schedules")
        inbox = captured()
        check(all(email.message_id.strip("<>") not in inbox for email in emails), "Failed SMTP attempts did not reach Mailpit")
        report = {"database": str(database), "failure_checks": checks, "native_calls_during_failure_stage": dict(calls), "failed_snapshot": projection()}
    elif args.stage == "deliver":
        report = json.loads(args.report.read_text(encoding="utf-8"))
        before = report["failed_snapshot"]
        check(projection() == before, "New process preserves the failed outbox, rendered content, retry counters and native logs")
        # The native future schedule was checked above. Advance only this QA
        # fixture so acceptance can deterministically exercise the next attempt.
        Email.objects.filter(order_notification__order_id=order_id, status=STATUS.requeued).update(scheduled_time=timezone.now())
        check(not run_once()["busy"], "Original Post Office command runs after the isolated SMTP fault is removed")
        after = projection()
        check(all(item["status"] == STATUS.sent and item["retries"] == 1 and len(item["logs"]) == 2 for item in after), "Real SMTP recovery succeeds with one failure and one success log for each email")
        check([item["message_id"] for item in before] == [item["message_id"] for item in after], "Retries preserve the original native Message-ID and queue row")
        report["recovery_checks"] = checks
        report["snapshot"] = after
    else:
        report = json.loads(args.report.read_text(encoding="utf-8")) if args.stage == "check" else {"database": str(database)}
        snapshot = projection()
        check(all(item["state"] == "queued" and item["status"] == STATUS.sent for item in snapshot), "All expected notification rows have been accepted by the local SMTP capture server")
        if args.stage == "check":
            check(snapshot == report["snapshot"], "After actual service restart every outbox row, MIME content hash, message ID and native delivery log is unchanged")
        report["snapshot"] = snapshot
        report["restart_checks" if args.stage == "check" else "checks"] = checks

    if args.stage != "fail":
        inbox = captured()
        selected = []
        for notice in notices.select_related("email"):
            message = inbox.get(notice.email.message_id.strip("<>"))
            check(message is not None, f"Mailpit actually received {notice.code} / {notice.pk}")
            detail = session.get("http://127.0.0.1:8025/api/v1/message/" + message["ID"], timeout=10).json()
            check("/fulfilment/" in detail["Text"] and "LOCAL TEST" in detail["HTML"], f"Received MIME has a private order link, HTML/plain content and test disclosure: {notice.pk}")
            selected.append(message["ID"])
        report["captured_mailpit_ids"] = selected
        if database == normal:
            # Read-only comparison of every original business row, including
            # the previous phase's completed parcels and return receipts.
            old = sqlite3.connect(f"file:{(root / 'data/backups/before-email.sqlite3').as_posix()}?mode=ro", uri=True)
            current = sqlite3.connect(f"file:{normal.as_posix()}?mode=ro", uri=True)
            tables = ["catalogue_product", "catalogue_productimage", "partner_stockrecord", "order_order", "order_line", "order_lineprice", "store_checkoutrecord", "store_fulfilmentshipment", "store_returnrequest", "store_returnreceipt", "store_returnreceiptline", "store_shipmentupdate", "order_shippingevent", "order_shippingeventquantity"]
            for table in tables:
                columns = [row[1] for row in old.execute(f'PRAGMA table_info("{table}")')]
                selected_columns = ",".join('"' + col + '"' for col in columns)
                rows = old.execute(f'SELECT {selected_columns} FROM "{table}"').fetchall()
                for row in rows:
                    check(current.execute(f'SELECT {selected_columns} FROM "{table}" WHERE id=?', (row[columns.index("id")],)).fetchone() == row, f"Original {table} row {row[columns.index('id')]} remains unchanged")
            check(current.execute('SELECT COUNT(*) FROM store_paypalpayment').fetchone()[0] == 0, "Normal database has no mocked PayPal capture")
            check(current.execute('PRAGMA integrity_check').fetchone()[0] == "ok" and not current.execute('PRAGMA foreign_key_check').fetchall(), "SQLite integrity and foreign-key checks pass")
            current.close(); old.close()
            credentials = json.loads((root / "data/local-admin.json").read_text(encoding="utf-8"))
            login = session.get("http://127.0.0.1:8001/dashboard/login/", timeout=10)
            token = BeautifulSoup(login.text, "html.parser").select_one('[name="csrfmiddlewaretoken"]')["value"]
            response = session.post(login.url, data={"username": credentials["username"], "password": credentials["password"], "csrfmiddlewaretoken": token, "next": "/dashboard/notifications/"}, headers={"Referer": login.url}, timeout=10)
            check(response.status_code == 200 and "Email notifications" in response.text, "Existing administrator login opens the actual notification dashboard")
            path = f"http://127.0.0.1:8001/dashboard/notifications/{notices.first().pk}/"
            response = session.get(path, timeout=10)
            check(response.status_code == 200 and "Captured locally" in response.text and "no-store" in response.headers.get("Cache-Control", ""), "Live notification detail shows native delivery logs and private cache headers")
            report["checks" if args.stage == "snapshot" else "restart_checks"] = checks

    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"stage": args.stage, "passed": len(checks), "emails": notices.count(), "report": str(args.report)}))


if __name__ == "__main__":
    main()
