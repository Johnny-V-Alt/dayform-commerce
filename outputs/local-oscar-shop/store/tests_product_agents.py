"""Local HTTP fixture exercises the real PraisonAI SDK, not real model quality."""
from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import uuid
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, override_settings
from django.utils import timezone
from oscar.core.loading import get_model

from .tests import IsolatedStoreTestCase
from .models import ProductAgentRun
from . import product_agents as service


def fixture_result(stage, payload):
    facts = payload["source"]["facts"]
    ids = [f["id"] for f in facts]
    if stage == "facts":
        return {"fact_ids": ids, "missing": []}
    if stage == "writer":
        return {"title": facts[0]["value"], "description": facts[1]["value"] or "Product information is incomplete.", "bullets": ["See the supplied product information."], "faq": [], "fact_ids": ids}
    return {"approved": True, "issues": []}


def fixture_call(stage, payload, cfg):
    return json.dumps(fixture_result(stage, payload)), {"input_tokens": 100, "output_tokens": 50}


class FixtureHandler(BaseHTTPRequestHandler):
    events = []

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.last_request = body
        candidates = []
        for m in body.get("messages", body.get("input", [])):
            content = m.get("content", "")
            if isinstance(content, str):
                candidates.append(content)
            elif isinstance(content, list):
                candidates.extend(p.get("text", "") for p in content if isinstance(p, dict))
        payload = None
        for text in candidates:
            start = text.find('{"stage"')
            if start >= 0:
                payload, _ = json.JSONDecoder().raw_decode(text[start:])
                break
        if payload is None:
            self.send_error(400, "Local fixture expected a structured workflow payload")
            return
        stage = payload["stage"]
        # Store only booleans/metadata, never credentials or source content.
        self.events.append({"stage": stage, "product_id": payload["source"]["product_id"], "key_matches": self.headers.get("Authorization") == "Bearer local-test-" + stage, "path": self.path})
        content = json.dumps(fixture_result(stage, payload))
        response = {"id": "chatcmpl-local-fixture", "object": "chat.completion", "created": 1,
                    "model": body["model"], "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}}
        if self.path == "/v1/responses":
            response = {"id": "resp_local_fixture", "object": "response", "created_at": 1,
                        "model": body["model"], "status": "completed", "error": None,
                        "output": [{"id": "msg_fixture", "type": "message", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": content, "annotations": []}]}],
                        "usage": {"input_tokens": 100, "output_tokens": 50, "total_tokens": 150},
                        "parallel_tool_calls": False, "tool_choice": "auto", "tools": [], "metadata": {}}
        encoded = json.dumps(response).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


class ProductAgentTests(IsolatedStoreTestCase):
    @classmethod
    def setUpTestData(cls):
        root = Path(settings.BASE_DIR).parents[1]
        call_command("loaddata", str(root / "sample-data/catalogue.json"), verbosity=0)
        cls.user = get_user_model().objects.create_superuser("agent-owner", "agent@example.test", "local-test-password")
        cls.other = get_user_model().objects.create_superuser("agent-other", "other@example.test", "local-test-password")
        cls.customer = get_user_model().objects.create_user("agent-customer", password="local-test-password")
        cls.product = get_model("catalogue", "Product").objects.order_by("id").first()

    def setUp(self):
        self.cfg = {"enabled": True, "base_url": "http://127.0.0.1:9999/v1", "agents": {
            stage: {"model": "gpt-4o-mini", "api_key": "local-test-" + stage, "input_usd_per_million": "0.15", "output_usd_per_million": "0.60"} for stage in service.STAGES}}
        override = override_settings(PRODUCT_AGENT_CONFIG=self.cfg)
        override.enable()
        self.addCleanup(override.disable)
        self.client.force_login(self.user)

    def make_run(self, product=None):
        return service.create_run(self.user, product or self.product, Decimal("0.10"))

    def complete(self, run=None):
        run = run or self.make_run()
        with patch.object(service, "praison_call", side_effect=fixture_call):
            service.run_one()
        run.refresh_from_db()
        self.assertEqual(run.status, "review", run.error_code)
        return run

    def test_real_sdk_three_stages_for_five_catalogue_products(self):
        FixtureHandler.events = []
        server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cfg = deepcopy(self.cfg)
        cfg["base_url"] = "http://127.0.0.1:" + str(server.server_port) + "/v1"
        try:
            with override_settings(PRODUCT_AGENT_CONFIG=cfg):
                products = list(get_model("catalogue", "Product").objects.exclude(structure="parent").order_by("id")[:5])
                self.assertEqual(len(products), 5)
                for product in products:
                    with self.subTest(product=product.pk):
                        before = service.product_snapshot(product)
                        run = self.make_run(product)
                        service.run_one()
                        run.refresh_from_db()
                        self.assertEqual(run.status, "review", run.error_code)
                        self.assertEqual(list(run.steps), list(service.STAGES))
                        self.assertEqual(run.steps["facts"]["missing"], service.missing_fields(before))
                        self.assertEqual(len(run.calls), 3)
                        self.assertEqual(service.accounted_cost(run), Decimal("0.000135"))
                        product.refresh_from_db()
                        self.assertEqual(service.product_snapshot(product), before)
                        self.assertContains(self.client.get(f"/dashboard/product-agents/{run.pk}/"), "Review and edit")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)
        self.assertEqual(len(FixtureHandler.events), 15)
        self.assertTrue(all(e["key_matches"] and e["path"] in ("/v1/chat/completions", "/v1/responses") for e in FixtureHandler.events))

    # Value: protects=worker retries are counted atomically despite a stale candidate;
    # fails_when=claim overwrites a newer attempts counter; why_new=serial retry test has no interleaving;
    # seam=none; no_claim=live multi-process database scheduling (forced interleaving).
    def test_stale_queue_candidate_cannot_reset_attempt_count(self):
        from django.db.models.query import QuerySet
        run = self.make_run()
        first = QuerySet.first
        interleaved = []
        def select(queryset):
            candidate = first(queryset)
            if queryset.model is ProductAgentRun and candidate and not interleaved:
                interleaved.append(True)
                ProductAgentRun.objects.filter(pk=run.pk).update(attempts=2)
            return candidate
        with patch.object(QuerySet, 'first', new=select), patch.object(service, 'praison_call', side_effect=fixture_call):
            service.run_one()
        run.refresh_from_db()
        self.assertEqual(run.attempts, 3)
        self.assertEqual(run.status, 'review')

    # Value: protects=a stale worker cannot adopt a successor's lease or spend its budget;
    # fails_when=post-claim reload uses only the task id; why_new=lease-loss tests start after reload;
    # seam=none; no_claim=live concurrent worker timing (forced interleaving).
    def test_claim_reload_cannot_adopt_successor_lease(self):
        from django.db.models.query import QuerySet
        run = self.make_run()
        update = QuerySet.update
        successor = uuid.uuid4()
        def claim(queryset, **values):
            changed = update(queryset, **values)
            if queryset.model is ProductAgentRun and values.get('status') == 'running' and 'attempts' in values:
                update(ProductAgentRun.objects.filter(pk=run.pk), lease=successor)
            return changed
        with patch.object(QuerySet, 'update', new=claim), patch.object(service, 'praison_call', side_effect=fixture_call) as model:
            service.run_one()
        run.refresh_from_db()
        self.assertEqual(run.lease, successor)
        self.assertEqual(run.status, 'running')
        self.assertEqual(run.calls, [])
        self.assertFalse(model.called)

    def test_review_edit_persist_apply_and_no_second_application(self):
        run = self.complete()
        path = f"/dashboard/product-agents/{run.pk}/"
        initial_title = run.product.title
        response = self.client.post(path, {"action": "save", "title": "Reviewed title", "description": '<script>alert("x")</script>', "revision": 0})
        self.assertEqual(response.status_code, 302)
        run.refresh_from_db()
        self.assertEqual(run.draft["title"], "Reviewed title")
        run.product.refresh_from_db()
        self.assertEqual(run.product.title, initial_title)
        # Emulate a restart by discarding model instances and re-reading stored state.
        restored = ProductAgentRun.objects.get(pk=run.pk)
        self.assertEqual(restored.revision, 1)
        self.assertEqual(self.client.post(path, {"action": "apply", "title": "Reviewed title", "description": "Reviewed description", "revision": 1}).status_code, 403)
        service.save_review(run.pk, self.user, "Reviewed title", '<script>alert("x")</script>', 1, apply=True)
        run.product.refresh_from_db()
        self.assertEqual(run.product.title, "Reviewed title")
        self.assertNotIn("<script>", run.product.description)
        with self.assertRaises(service.AgentPilotError):
            service.save_review(run.pk, self.user, "Again", "Again", 2, apply=True)

    def test_changed_source_and_stale_editor_are_rejected(self):
        run = self.complete()
        with self.assertRaises(service.AgentPilotError):
            service.save_review(run.pk, self.user, "Title", "Description", 99)
        run.product.description = "Changed independently"
        run.product.save()
        with self.assertRaisesMessage(service.AgentPilotError, "product_changed"):
            service.save_review(run.pk, self.user, "Title", "Description", 0, apply=True)

    def test_auth_ownership_and_csrf(self):
        run = self.complete()
        path = f"/dashboard/product-agents/{run.pk}/"
        self.client.logout()
        self.assertEqual(self.client.get(path).status_code, 302)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(path).status_code, 403)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(path).status_code, 404)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.user)
        self.assertEqual(csrf.post(path, {"action": "retry"}).status_code, 403)

    def test_idempotent_create(self):
        key = uuid.uuid4()
        a = service.create_run(self.user, self.product, "0.1", key)
        b = service.create_run(self.user, self.product, "0.1", key)
        self.assertEqual(a.pk, b.pk)

    def test_create_and_apply_via_dashboard_forms(self):
        path = "/dashboard/product-agents/"
        key = str(uuid.uuid4())
        response = self.client.post(path, {"product": self.product.pk, "budget_usd": "0.10", "request_key": key})
        self.assertEqual(response.status_code, 302)
        duplicate = self.client.post(path, {"product": self.product.pk, "budget_usd": "0.10", "request_key": key})
        self.assertEqual(duplicate.url, response.url)
        self.assertEqual(ProductAgentRun.objects.filter(request_key=key).count(), 1)
        run = self.complete(ProductAgentRun.objects.get(request_key=key))
        posted = self.client.post(response.url, {"action": "apply", "title": "Approved via form", "description": "Facts reviewed by merchant.", "revision": 0, "confirmed": "on"})
        self.assertEqual(posted.status_code, 302)
        run.refresh_from_db()
        self.assertEqual(run.status, "applied")

    def test_fixture_publication_is_blocked(self):
        run = self.complete()
        run.review["fixture_only"] = True
        run.save(update_fields=["review"])
        with self.assertRaisesMessage(service.AgentPilotError, "test_fixture_cannot_be_published"):
            service.save_review(run.pk, self.user, "Fixture", "Do not publish", 0, apply=True)

    def test_configuration_disabled_and_budget_before_network(self):
        with override_settings(PRODUCT_AGENT_CONFIG={"enabled": False}):
            with self.assertRaisesMessage(service.AgentPilotError, "not_configured"):
                self.make_run()
        run = self.make_run()
        cfg = deepcopy(self.cfg)
        cfg["agents"]["facts"]["input_usd_per_million"] = "1000000"
        with override_settings(PRODUCT_AGENT_CONFIG=cfg), patch.object(service, "praison_call") as call:
            service.run_one()
            call.assert_not_called()
        run.refresh_from_db()
        self.assertEqual(run.error_code, "budget_exceeded")

    def test_failure_retry_resumes_and_keeps_uncertain_charge(self):
        run = self.make_run()
        def failing(stage, payload, cfg):
            if stage == "checker":
                raise RuntimeError("credential-local-secret-must-not-be-saved")
            return fixture_call(stage, payload, cfg)
        with patch.object(service, "praison_call", side_effect=failing):
            service.run_one()
        run.refresh_from_db()
        self.assertEqual(run.status, "failed")
        self.assertNotIn("credential", run.error_code)
        self.assertEqual(list(run.steps), ["facts", "writer"])
        self.assertGreater(service.accounted_cost(run), Decimal("0.00009"))
        service.retry_run(run)
        with patch.object(service, "praison_call", side_effect=fixture_call) as call:
            service.run_one()
            self.assertEqual(call.call_count, 1)
        run.refresh_from_db()
        self.assertEqual(run.status, "review")
        self.assertEqual(len(run.calls), 4)
        self.assertEqual(run.calls[2]["state"], "started")

    def test_worker_interruption_requires_explicit_retry(self):
        run = self.make_run()
        ProductAgentRun.objects.filter(pk=run.pk).update(status="running", lease=uuid.uuid4(), lease_until=timezone.now() - timedelta(seconds=1))
        self.assertIsNone(service.run_one())
        run.refresh_from_db()
        self.assertEqual(run.error_code, "worker_interrupted")
        service.retry_run(run)
        self.complete(run)

    def test_invented_references_and_bad_json_cannot_be_published(self):
        run = self.make_run()
        with patch.object(service, "praison_call", return_value=('{"fact_ids":["invented"],"missing":[]}', {"input_tokens": 100, "output_tokens": 50})):
            service.run_one()
        run.refresh_from_db()
        self.assertEqual(run.error_code, "invented_fact_reference")
        self.assertEqual(run.draft, {})
        with self.assertRaises(service.AgentPilotError):
            service.money("NaN")

    def test_unsupported_claims_flagged_even_if_checker_approves(self):
        run = self.make_run()
        def inaccurate(stage, payload, cfg):
            result = fixture_result(stage, payload)
            if stage == "writer":
                result["description"] = "FDA certified and waterproof."
            return json.dumps(result), {"input_tokens": 100, "output_tokens": 50}
        with patch.object(service, "praison_call", side_effect=inaccurate):
            service.run_one()
        run.refresh_from_db()
        self.assertEqual(run.status, "review")
        self.assertFalse(run.review["approved"])
        self.assertTrue(run.review["issues"])
