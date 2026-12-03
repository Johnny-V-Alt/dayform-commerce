from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from post_office.models import Email

from store.operations import scrub_sentry, report_health


class OperationsTests(TestCase):
    def test_readiness_fails_closed_for_missing_stale_or_failed_worker(self):
        with TemporaryDirectory() as directory, override_settings(DATA_DIR=Path(directory), SECURE_SSL_REDIRECT=False):
            self.assertEqual(self.client.get("/health/ready/").status_code, 503)
            for name in ("email", "paypal"):
                (Path(directory) / f"{name}-health.json").write_text(json.dumps({"checked_at": datetime.now(timezone.utc).isoformat(), "healthy": True}))
            self.assertEqual(self.client.get("/health/ready/").status_code, 200)
            (Path(directory) / "email-health.json").write_text(json.dumps({"checked_at": (datetime.now(timezone.utc) - timedelta(minutes=3)).isoformat(), "healthy": True}))
            self.assertEqual(self.client.get("/health/ready/").status_code, 503)
            (Path(directory) / "email-health.json").write_text(json.dumps({"checked_at": datetime.now(timezone.utc).isoformat(), "healthy": False}))
            self.assertEqual(self.client.get("/health/ready/").status_code, 503)
            self.assertEqual(self.client.get("/health/live/").json(), {"status": "ok"})

    def test_export_preserves_post_office_lists_for_native_loaddata(self):
        email = Email.objects.create(from_email="shop@example.test", to=["one@example.test", "two@example.test"], cc=[], bcc=[], subject="Serializer regression")
        with TemporaryDirectory() as directory:
            file = Path(directory) / "business.json"
            call_command("export_business", output=str(file), verbosity=0)
            email.delete()
            call_command("loaddata", str(file), verbosity=0)
            restored = Email.objects.get(subject="Serializer regression")
            self.assertEqual(restored.to, ["one@example.test", "two@example.test"])
            self.assertEqual(restored.cc, [])
            self.assertEqual(restored.bcc, [])

    def test_sentry_scrubs_request_user_and_frame_local_variables(self):
        event = {"request": {"password": "secret"}, "user": {"email": "customer@example.test"}, "extra": {"token": "secret"},
                 "logentry": {"formatted": "customer@example.test"},
                 "exception": {"values": [{"value": "secret", "stacktrace": {"frames": [{"filename": "service.py", "vars": {"password": "secret"}}]}}]}}
        clean = scrub_sentry(event, {})
        self.assertNotIn("request", clean)
        self.assertNotIn("user", clean)
        self.assertNotIn("extra", clean)
        self.assertNotIn("vars", clean["exception"]["values"][0]["stacktrace"]["frames"][0])
        self.assertNotIn("secret", json.dumps(clean))
        self.assertNotIn("customer@example.test", json.dumps(clean))

    def test_healthchecks_api_ping_distinguishes_success_and_failure(self):
        with patch.dict("os.environ", {"HEALTHCHECKS_BACKUP_URL": "http://127.0.0.1/ping/local-test"}), patch("store.operations.requests.get") as request:
            report_health("backup", True)
            request.assert_called_with("http://127.0.0.1/ping/local-test", timeout=5)
            report_health("backup", False)
            request.assert_called_with("http://127.0.0.1/ping/local-test/fail", timeout=5)

    def test_native_sentry_sdk_uses_scrubber_before_transport(self):
        import sentry_sdk
        from sentry_sdk.transport import Transport
        envelopes = []
        class RecordingTransport(Transport):
            def capture_envelope(self, envelope):
                envelopes.append(envelope)
        client = sentry_sdk.Client(dsn="http://public@127.0.0.1/1", transport=RecordingTransport,
                                   default_integrations=False, before_send=scrub_sentry, send_default_pii=False)
        try:
            event_id = client.capture_event({"message": "secret-customer-value", "user": {"email": "private@example.test"},
                                             "exception": {"values": [{"type": "ValueError", "value": "secret-customer-value"}]}})
            self.assertTrue(event_id)
            self.assertEqual(len(envelopes), 1)
            event = envelopes[0].items[0].get_event()
            self.assertNotIn("secret-customer-value", json.dumps(event))
            self.assertNotIn("private@example.test", json.dumps(event))
        finally:
            client.close()
