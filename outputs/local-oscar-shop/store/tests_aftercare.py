"""Deterministic business contracts; real SDK protocol tests are labelled fixtures."""
import json
import threading
import uuid
from copy import deepcopy
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, RequestFactory, override_settings, TransactionTestCase
from django.utils import timezone
from django.core.exceptions import PermissionDenied
from django.http import Http404
from asgiref.sync import async_to_sync
from .tests import IsolatedStoreTestCase
from .models import CareSession, CareTask, CareApproval, CareDocument, CareMessage, ReturnRequest, OrderNotification, PayPalRefund
from . import aftercare_tools as t, aftercare_agent as a, aftercare_knowledge as k
from .aftercare_demo import seed_order


def policies():
    for row in json.loads((settings.BASE_DIR / 'aftercare-policies.demo.json').read_text(encoding='utf-8')):
        k.upsert(**row)


class ProtocolFixture(BaseHTTPRequestHandler):
    """Deterministic HTTP responses, never labelled genuine model generation."""
    def log_message(self, *args):
        pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.calls.append({'path': self.path, 'model': body.get('model'), 'response_format': body.get('response_format')})
        if self.path.endswith('/embeddings'):
            result = {'data': [{'embedding': [0.1, 0.2, 0.3]}], 'usage': {'prompt_tokens': 4, 'total_tokens': 4}}
        elif self.path.endswith('/rerank'):
            result = {'results': [{'index': i, 'relevance_score': 0.9} for i in reversed(range(len(body['documents'])))]}
        else:
            payload = None
            for message in body.get('messages', body.get('input', [])):
                content = message.get('content', '')
                if isinstance(content, list):
                    content = '\n'.join(p.get('text', '') for p in content)
                at = content.find('{"history"')
                if at >= 0:
                    payload, _ = json.JSONDecoder().raw_decode(content[at:])
            if payload is None:
                self.send_error(400)
                return
            role = payload['agent_role']
            self.server.calls[-1]['agent_role'] = role
            steps = [s for s in payload['steps'] if 'tool' in s]
            if role == 'order':
                command = ({'tool': 'get_order_summary', 'arguments': {}} if not steps else
                    {'tool': 'get_shipment_status', 'arguments': {}} if len(steps) == 1 else {'handoff': 'policy'})
            elif role == 'policy':
                command = {'tool': 'search_policy', 'arguments': {'query': 'damaged returns'}} if not steps else {'handoff': 'coordinator'}
            else:
                line = payload['handoffs']['order_facts']['order_summary']['lines'][0]['line_id']
                command = {'tool': 'preview_return', 'arguments': {'line_id': line, 'quantity': 1, 'reason': 'One mug is broken'}}
                schema=(body.get('response_format') or {}).get('json_schema',{}).get('schema',{})
                if 'action' in schema.get('properties',{}):
                    command={'action':'preview_return','answer':'','citations':[],
                        'line_id':line,'quantity':1,'reason':'One mug is broken'}
            content = json.dumps(command)
            result = {'id': 'fixture-chat', 'object': 'chat.completion', 'created': 1, 'model': body['model'],
                'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': content}, 'finish_reason': 'stop'}],
                'usage': {'prompt_tokens': 100, 'completion_tokens': 30, 'total_tokens': 130}}
            if self.path.endswith('/responses'):
                result = {'id': 'resp_fixture', 'object': 'response', 'created_at': 1, 'model': body['model'],
                    'status': 'completed', 'error': None, 'output': [{'id': 'msg_fixture', 'type': 'message',
                    'role': 'assistant', 'status': 'completed', 'content': [{'type': 'output_text', 'text': content, 'annotations': []}]}],
                    'usage': {'input_tokens': 100, 'output_tokens': 30, 'total_tokens': 130}}
        if getattr(self.server, 'omit_usage', False):
            result.pop('usage', None)
        encoded = json.dumps(result).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


def fixture_server():
    server = ThreadingHTTPServer(('127.0.0.1', 0), ProtocolFixture)
    server.calls = []
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


class AftercareTests(IsolatedStoreTestCase):
    def test_response_lost_after_commit_replay_returns_same_application(self):
        approval = self.preview()
        path = '/assistant/sessions/'+str(self.session.pk)+'/'
        payload = {'action':'confirm','approval_id':str(approval.pk),'digest':approval.digest,'confirm':'yes'}
        with patch('store.aftercare_views.redirect', side_effect=TimeoutError('response lost after commit')):
            with self.assertRaises(TimeoutError):
                self.client.post(path, payload)
        committed = CareApproval.objects.get(pk=approval.pk)
        self.assertEqual(committed.status, 'submitted')
        self.assertEqual(self.client.post(path, payload).status_code, 302)
        self.assertEqual(CareApproval.objects.get(pk=approval.pk).result_id, committed.result_id)
        self.assertEqual(ReturnRequest.objects.filter(order=self.order).count(), 1)
        self.assertEqual(OrderNotification.objects.filter(order=self.order).count(), 1)
        self.assertFalse(PayPalRefund.objects.exists())

    def test_unsupported_photo_workflow_is_never_published(self):
        task = self.at_coordinator(self.task('Explain the return process only.'))
        with patch.object(a, 'decision', return_value=(json.dumps({'answer':'Upload photos and we will automatically refund you.', 'citations':[]}),10,5)):
            a.run_one()
        task.refresh_from_db()
        self.assertEqual(task.status, 'failed')
        self.assertFalse(self.session.messages.filter(role='assistant', content__contains='Upload photos').exists())

    def setUp(self):
        self.user = get_user_model().objects.create_user('buyer', 'buyer@example.test', 'test-only')
        self.other = get_user_model().objects.create_user('other', 'other@example.test', 'test-only')
        self.order = seed_order(self.user)
        self.line = self.order.lines.get()
        self.client.force_login(self.user)
        self.request = RequestFactory().get('/')
        self.request.user, self.request.session = self.user, self.client.session
        self.session = t.session_for(self.request, self.order.number)
        policies()
        self.cfg = deepcopy(settings.AFTERCARE)
        self.cfg.update(enabled=True, model='local-fixture', api_key='fixture-only',
            base_url='http://127.0.0.1:9999/v1', input_price='0.15', output_price='0.60')
        self.override = override_settings(AFTERCARE=self.cfg)
        self.override.enable()
        self.addCleanup(self.override.disable)

    def task(self, text='Where is my order? One mug is broken. Return one please.'):
        return a.enqueue(self.session, text, uuid.uuid4())

    def preview(self):
        task = self.task()
        result = t.preview_return(self.session, task, self.line.pk, 1, 'One mug is broken')
        return CareApproval.objects.get(pk=result['approval_id'])

    def at_coordinator(self, task):
        """Seed already-verified handoffs for focused coordinator failure tests."""
        task.agent_role = 'coordinator'
        task.handoffs = {'order_facts': {'order_summary': t.summary(self.session), 'shipment_status': t.shipment_status(self.session)},
            'policy_evidence': {**k.search(self.session, 'damaged returns'),
                'conflict': False, 'return_policy_ids': list(CareDocument.objects.filter(key='returns',active=True).values_list('pk',flat=True))}}
        task.save()
        return task

    def test_order_summary_real_amount_and_quantities(self):
        self.assertEqual(t.summary(self.session)['total'], '40.00')
        self.assertEqual(t.summary(self.session)['lines'][0]['return_available'], 2)

    def test_shipment_status_is_stored_not_invented(self):
        self.assertEqual(t.shipment_status(self.session)['parcels'][0]['status'], 'delivered')

    def test_other_user_order_hidden(self):
        self.request.user = self.other
        with self.assertRaises(Http404):
            t.authorize_order(self.request, self.order.number)

    def test_no_model_identity_argument(self):
        with self.assertRaises(ValueError):
            t.dispatch(self.session, None, 'get_order_summary', {'user_id': self.other.pk})

    def test_guest_valid_hash_and_cookie(self):
        guest = Client()
        result = guest.post(f'/assistant/guest/{self.order.number}/{self.order.verification_hash()}/')
        self.assertEqual(result.status_code, 302)
        self.assertEqual(guest.get(result.url).status_code, 200)

    def test_guest_wrong_hash_hidden(self):
        self.assertEqual(Client().get(f'/assistant/guest/{self.order.number}/bad/').status_code, 404)

    def test_guest_session_cannot_be_reused_by_another_browser(self):
        guest = Client()
        result = guest.post(f'/assistant/guest/{self.order.number}/{self.order.verification_hash()}/')
        self.assertEqual(Client().get(result.url).status_code, 403)

    def test_preview_does_not_create_return(self):
        self.preview()
        self.assertEqual(ReturnRequest.objects.count(), 0)

    def test_missing_reason(self):
        with self.assertRaises(ValueError):
            t.preview_return(self.session, self.task(), self.line.pk, 1, '')

    def test_zero_quantity(self):
        with self.assertRaises(ValueError):
            t.preview_return(self.session, self.task(), self.line.pk, 0, 'broken')

    def test_negative_quantity(self):
        with self.assertRaises(ValueError):
            t.preview_return(self.session, self.task(), self.line.pk, -1, 'broken')

    def test_excess_quantity(self):
        with self.assertRaises(ValueError):
            t.preview_return(self.session, self.task(), self.line.pk, 3, 'broken')

    def test_foreign_line(self):
        with self.assertRaises(ValueError):
            t.preview_return(self.session, self.task(), 999999, 1, 'broken')

    def test_boolean_quantity_rejected(self):
        with self.assertRaises(ValueError):
            t.preview_return(self.session, self.task(), self.line.pk, True, 'broken')

    def test_confirmation_required(self):
        p = self.preview()
        with self.assertRaises(ValueError):
            t.submit_return(self.request, p.pk, p.digest, False)
        self.assertFalse(ReturnRequest.objects.exists())

    def test_submit_reuses_business_service_and_outbox(self):
        p = self.preview()
        claim = t.submit_return(self.request, p.pk, p.digest, True)
        self.assertEqual(claim.lines.get().quantity, 1)
        self.assertEqual(claim.created_by_id, self.user.pk)
        self.assertEqual(OrderNotification.objects.filter(code='RETURN_REQUESTED').count(), 1)
        self.assertEqual(PayPalRefund.objects.count(), 0)

    def test_duplicate_submission(self):
        p = self.preview()
        one = t.submit_return(self.request, p.pk, p.digest, True)
        two = t.submit_return(self.request, p.pk, p.digest, True)
        self.assertEqual(one.pk, two.pk)
        self.assertEqual(ReturnRequest.objects.count(), 1)

    def test_changed_digest_requires_reconfirmation(self):
        p = self.preview()
        with self.assertRaises(ValueError):
            t.submit_return(self.request, p.pk, 'tampered', True)

    def test_changed_payload_rejected(self):
        p = self.preview()
        p.payload['reason'] = 'different'
        p.save()
        with self.assertRaises(ValueError):
            t.submit_return(self.request, p.pk, p.digest, True)

    def test_expired_preview(self):
        p = self.preview()
        p.expires_at = timezone.now() - timedelta(seconds=1)
        p.save()
        with self.assertRaises(ValueError):
            t.submit_return(self.request, p.pk, p.digest, True)

    def test_decline_creates_no_return(self):
        p = self.preview()
        CareTask.objects.filter(pk=p.task_id).update(status='awaiting_confirmation')
        counts=(ReturnRequest.objects.count(),PayPalRefund.objects.count(),OrderNotification.objects.count())
        self.order.refresh_from_db(); self.line.refresh_from_db()
        before_order=(self.order.status,self.order.total_incl_tax)
        before_line=(self.line.quantity,self.line.line_price_incl_tax)
        self.client.post(f'/assistant/sessions/{self.session.pk}/', {'action': 'decline', 'approval_id': p.pk})
        p.refresh_from_db()
        self.assertEqual(p.status, 'declined')
        self.assertEqual(CareTask.objects.get(pk=p.task_id).status,'declined')
        self.assertEqual((ReturnRequest.objects.count(),PayPalRefund.objects.count(),OrderNotification.objects.count()),counts)
        self.order.refresh_from_db(); self.line.refresh_from_db()
        self.assertEqual((self.order.status,self.order.total_incl_tax),before_order)
        self.assertEqual((self.line.quantity,self.line.line_price_incl_tax),before_line)
        with self.assertRaises(ValueError):
            t.submit_return(self.request, p.pk, p.digest, True)

    def test_quantity_rechecked_after_other_return(self):
        p = self.preview()
        from .fulfilment_service import request_return
        request_return(self.order.pk, uuid.uuid4(), {self.line.pk: 2}, 'another request')
        with self.assertRaises(ValueError):
            t.submit_return(self.request, p.pk, p.digest, True)

    def test_policy_change_reconfirmation(self):
        p = self.preview()
        k.upsert('returns', 'Changed', 'New demo review policy', '/store-information/', {'mode': 'demo'})
        with self.assertRaises(ValueError):
            t.submit_return(self.request, p.pk, p.digest, True)

    def test_policy_not_applicable(self):
        CareDocument.objects.filter(key='returns').update(conditions={'mode': 'production'})
        with self.assertRaises(ValueError):
            self.preview()

    def test_conflicting_returns_policy(self):
        d = CareDocument.objects.get(key='returns')
        d.pk, d.version = None, 99
        d.save()
        with self.assertRaises(ValueError):
            self.preview()

    def test_incremental_index_no_duplicate_and_old_version_excluded(self):
        policies()
        self.assertEqual(CareDocument.objects.filter(key='returns').count(), 1)
        k.upsert('returns', 'Replacement', 'damaged returns replacement', '/store-information/', {'mode': 'demo'})
        found = k.search(self.session, 'damaged returns')
        self.assertTrue(all(c['version'] == 2 for c in found['citations'] if c['title'] == 'Replacement'))
        self.assertEqual(CareDocument.objects.filter(key='returns', active=True).count(), 1)

    def test_no_sources_explicit_warning(self):
        CareDocument.objects.update(active=False)
        self.assertTrue(k.search(self.session, 'returns')['warning'])

    def test_vector_not_silently_keyword_on_sqlite(self):
        self.cfg['strategy'] = 'vector'
        with self.assertRaisesRegex(ValueError, 'postgresql'):
            k.search(self.session, 'returns')

    def test_model_cannot_submit(self):
        with self.assertRaises(ValueError):
            t.dispatch(self.session, self.task(), 'submit_return', {})

    def test_enqueue_idempotency(self):
        key = uuid.uuid4()
        self.assertEqual(a.enqueue(self.session, 'where?', key).pk, a.enqueue(self.session, 'where?', key).pk)
        with self.assertRaises(ValueError):
            a.enqueue(self.session, 'changed', key)

    def test_end_to_end_agent_tool_loop(self):
        task = self.task()
        decisions = [
            {'tool': 'get_order_summary', 'arguments': {}}, {'tool': 'get_shipment_status', 'arguments': {}},
            {'handoff': 'policy'}, {'tool': 'search_policy', 'arguments': {'query': 'damaged returns'}},
            {'handoff': 'coordinator'},
            {'tool': 'preview_return', 'arguments': {'line_id': self.line.pk, 'quantity': 1, 'reason': 'One mug broken'}}]
        with patch.object(a, 'decision', side_effect=[(json.dumps(d), 100, 20) for d in decisions]):
            a.run_one()
        task.refresh_from_db()
        self.assertEqual(task.status, 'awaiting_confirmation')
        p = CareApproval.objects.get(task=task)
        self.client.post(f'/assistant/sessions/{self.session.pk}/',
            {'action': 'confirm', 'approval_id': p.pk, 'digest': p.digest, 'confirm': 'yes'})
        self.assertEqual(ReturnRequest.objects.count(), 1)
        self.assertContains(self.client.get(f'/assistant/sessions/{self.session.pk}/'), 'Actual return request')

    def test_missing_info_model_clarification_completes_without_write(self):
        task = self.at_coordinator(self.task('Something is damaged'))
        with patch.object(a, 'decision', return_value=(json.dumps({'answer': 'Which item and how many?', 'citations': []}), 10, 5)):
            a.run_one()
        task.refresh_from_db()
        self.assertEqual(task.status, 'completed')
        self.assertEqual(ReturnRequest.objects.count(), 0)

    def test_timeout_keeps_reservation_and_failure_not_success(self):
        task = self.task()
        with patch.object(a, 'decision', side_effect=TimeoutError('secret-never-log')):
            a.run_one()
        task.refresh_from_db()
        self.assertEqual(task.status, 'failed')
        self.assertEqual(task.model_calls.get().state, 'reserved')
        self.assertNotIn('secret', task.error)

    def test_missing_usage_stops(self):
        task = self.task()
        with patch.object(a, 'decision', return_value=('{}', None, None)):
            a.run_one()
        task.refresh_from_db()
        self.assertEqual(task.error, 'provider_usage_missing')

    def test_sdk_omitted_usage_keeps_reservation_and_stops(self):
        server = fixture_server()
        server.omit_usage = True
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        cfg = {**self.cfg, 'base_url': f'http://127.0.0.1:{server.server_port}/v1'}
        task = self.task()
        with override_settings(AFTERCARE=cfg):
            a.run_one()
        task.refresh_from_db()
        call = task.model_calls.get()
        self.assertEqual((task.status, task.error), ('failed', 'provider_usage_missing'))
        self.assertEqual(call.state, 'usage_unknown')
        self.assertIsNone(call.input_tokens)
        self.assertIsNone(call.estimated_usd)
        self.assertGreater(call.reserved_usd, 0)

    def test_step_limit(self):
        task = self.task()
        with patch.object(a, 'decision', return_value=(json.dumps({'tool': 'get_order_summary', 'arguments': {}}), 10, 5)), patch.object(t, 'summary', wraps=t.summary) as query:
            a.run_one()
        self.assertEqual(query.call_count, 1)
        task.refresh_from_db()
        self.assertEqual((task.error, task.calls), ('step_limit', a.MAX_CALLS))

    def test_budget_before_network(self):
        self.cfg['budget'] = '0'
        task = self.task()
        with patch.object(a, 'decision') as model:
            a.run_one()
        self.assertFalse(model.called)
        task.refresh_from_db()
        self.assertEqual(task.error, 'budget_exhausted')

    def test_restart_stale_lease_requires_retry(self):
        task = self.task()
        task.status, task.lease_until = 'running', timezone.now() - timedelta(seconds=1)
        task.save()
        a.recover()
        task.refresh_from_db()
        self.assertEqual(task.error, 'worker_interrupted')
        a.retry(task)
        task.refresh_from_db()
        self.assertEqual(task.status, 'queued')

    def test_waiting_confirmation_survives_worker_restart(self):
        p = self.preview()
        CareTask.objects.filter(pk=p.task_id).update(status='awaiting_confirmation')
        self.assertFalse(a.run_one())
        self.assertEqual(t.submit_return(self.request, p.pk, p.digest, True).pk, p.request_id)

    def test_progress_permissions(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(f'/assistant/sessions/{self.session.pk}/progress/').status_code, 403)

    def test_csrf_and_get_cannot_submit(self):
        p = self.preview()
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.user)
        url = f'/assistant/sessions/{self.session.pk}/'
        self.assertEqual(csrf.post(url, {'action': 'confirm', 'approval_id': p.pk}).status_code, 403)
        self.client.get(url, {'action': 'confirm', 'approval_id': p.pk})
        self.assertFalse(ReturnRequest.objects.exists())
        self.assertEqual(self.client.get(url)['Referrer-Policy'], 'same-origin')

    def test_unsupported_citation_fails(self):
        task = self.at_coordinator(self.task())
        with patch.object(a, 'decision', return_value=(json.dumps({'answer': 'Invented', 'citations': [99999]}), 10, 5)):
            a.run_one()
        task.refresh_from_db()
        self.assertEqual(task.error, 'unsupported_citation')

    def test_unknown_tool_and_xss_remain_data(self):
        task = self.task('<script>alert(1)</script>')
        with patch.object(a, 'decision', return_value=(json.dumps({'tool': 'refund', 'arguments': {}}), 10, 5)):
            a.run_one()
        self.assertNotContains(self.client.get(f'/assistant/sessions/{self.session.pk}/'), '<script>alert(1)</script>')
        task.refresh_from_db()
        self.assertEqual(task.status, 'failed')

    def test_real_praison_sdk_http_fixture_end_to_end(self):
        server = fixture_server()
        try:
            self.cfg['base_url'] = f'http://127.0.0.1:{server.server_port}/v1'
            self.cfg['structured_decisions'] = True
            task = self.task()
            from praisonaiagents import Agent as SDKAgent
            with patch('praisonaiagents.Agent', wraps=SDKAgent) as constructors:
                a.run_one()
            self.assertEqual(constructors.call_count, 3)
            self.assertEqual({c.kwargs['name'] for c in constructors.call_args_list},
                {'Order_query_agent','Policy_retrieval_agent','Aftercare_coordinator_agent'})
            task.refresh_from_db()
            self.assertEqual(task.status, 'awaiting_confirmation', task.error)
            self.assertEqual(len(server.calls), 6)
            self.assertEqual([c['agent_role'] for c in server.calls], ['order','order','order','policy','policy','coordinator'])
            schema=server.calls[2]['response_format']['json_schema']['schema']
            self.assertEqual(schema['properties']['handoff']['enum'],['policy'])
            self.assertNotIn('handoff',server.calls[0]['response_format']['json_schema']['schema']['properties'])
            self.assertEqual(list(task.events.filter(kind='agent_handoff').values_list('data__to',flat=True)), ['policy','coordinator'])
            self.assertTrue(all(c.input_tokens == 100 and c.output_tokens == 30 for c in task.model_calls.all()))
            p = CareApproval.objects.get(task=task)
            self.assertEqual(t.submit_return(self.request, p.pk, p.digest, True).pk, p.request_id)
        finally:
            server.shutdown()
            server.server_close()

    def test_embedding_and_rerank_actual_http_protocol(self):
        server = fixture_server()
        try:
            url = f'http://127.0.0.1:{server.server_port}/v1'
            self.cfg.update(embedding_url=url + '/embeddings', embedding_key='fixture',
                embedding_model='fixture-embedding', dimensions=3, rerank=True,
                rerank_url=url + '/rerank', rerank_key='fixture', rerank_model='fixture-rerank')
            task = self.task()
            task.status, task.lease, task.lease_until = 'running', uuid.uuid4(), timezone.now()+timedelta(minutes=5)
            task.save()
            self.assertEqual(k.embed('damaged mug', task), [0.1, 0.2, 0.3])
            self.assertTrue(k.search(self.session, 'demo returns', task=task)['reranked'])
            self.assertEqual(len(server.calls), 2)
            self.assertEqual(task.model_calls.get(model='embedding:fixture-embedding').input_tokens, 4)
            self.assertIsNone(task.model_calls.get(model='rerank:fixture-rerank').input_tokens)
        finally:
            server.shutdown()
            server.server_close()

    def test_official_mcp_client_discovery_calls_and_auth(self):
        from mcp.shared.memory import create_connected_server_and_client_session
        from .aftercare_mcp import build_server
        server = build_server(self.session.pk, self.client.session.session_key)
        async def exercise():
            async with create_connected_server_and_client_session(server) as client:
                names = {x.name for x in (await client.list_tools()).tools}
                self.assertEqual(names, {'get_order_summary', 'get_shipment_status', 'search_policy', 'preview_return'})
                result = await client.call_tool('get_order_summary', {})
                self.assertFalse(result.isError)
                self.assertEqual(result.structuredContent['number'], self.order.number)
                result = await client.call_tool('preview_return', {'line_id': self.line.pk, 'quantity': 1, 'reason': 'broken'})
                self.assertFalse(result.isError)
                self.assertEqual(result.structuredContent['payload']['quantities'], {str(self.line.pk): 1})
            invalid = build_server(self.session.pk, 'invalid-session')
            async with create_connected_server_and_client_session(invalid) as client:
                result = await client.call_tool('get_order_summary', {})
                self.assertTrue(result.isError)
        async_to_sync(exercise)()
        self.assertFalse(CareApproval.objects.exists())
        self.assertFalse(ReturnRequest.objects.exists())

    def test_submission_completes_task_in_same_transaction(self):
        p = self.preview()
        CareTask.objects.filter(pk=p.task_id).update(status='awaiting_confirmation')
        t.submit_return(self.request, p.pk, p.digest, True)
        self.assertEqual(CareTask.objects.get(pk=p.task_id).status, 'completed')
        self.assertTrue(self.session.messages.filter(content__contains=str(p.request_id)).exists())
        second = self.preview()
        self.order.status = 'Cancelled'
        self.order.save(update_fields=['status'])
        with self.assertRaisesRegex(ValueError, 'order state'):
            t.submit_return(self.request, second.pk, second.digest, True)
        self.assertEqual(ReturnRequest.objects.count(), 1)

    def test_expired_preview_can_start_new_task(self):
        p = self.preview()
        CareTask.objects.filter(pk=p.task_id).update(status='awaiting_confirmation')
        CareApproval.objects.filter(pk=p.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        t.reconcile_previews(self.session)
        self.assertEqual(CareTask.objects.get(pk=p.task_id).status, 'needs_input')
        self.assertEqual(self.task('Please update the preview').status, 'queued')

    def test_retry_cannot_bypass_single_active_task(self):
        old = self.task()
        CareTask.objects.filter(pk=old.pk).update(status='failed')
        self.task('New request')
        with self.assertRaises(ValueError):
            a.retry(old)

    def test_stale_worker_cannot_publish_after_lease_loss(self):
        task = self.at_coordinator(self.task())
        def late_model(*args):
            CareTask.objects.filter(pk=task.pk).update(status='failed', error='worker_interrupted', lease=None)
            return json.dumps({'answer': 'Late response must not appear', 'citations': []}), 10, 5
        with patch.object(a, 'decision', side_effect=late_model):
            a.run_one()
        task.refresh_from_db()
        self.assertEqual((task.status, task.error), ('failed', 'worker_interrupted'))
        self.assertFalse(self.session.messages.filter(content__contains='Late response').exists())

    def test_retrieval_budget_checked_before_external_request(self):
        task = self.task()
        task.status, task.lease, task.lease_until = 'running', uuid.uuid4(), timezone.now()+timedelta(minutes=5)
        task.save()
        self.cfg.update(budget='0', embedding_model='fixture', embedding_input_price='1')
        with patch.object(k, 'provider_post') as provider:
            with self.assertRaisesRegex(ValueError, 'budget_exhausted'):
                k.embed('mug', task)
        self.assertFalse(provider.called)

    def test_specialists_cannot_cross_tool_permissions(self):
        forbidden = [('order','search_policy',{'query':'returns'}),
            ('policy','get_order_summary',{}), ('coordinator','get_shipment_status',{})]
        for role, tool, arguments in forbidden:
            task = self.task('Permission check '+role)
            task.agent_role = role
            task.save()
            with patch.object(a, 'decision', return_value=(json.dumps({'tool':tool,'arguments':arguments}),10,5)):
                a.run_one()
            task.refresh_from_db()
            self.assertEqual(task.error,'agent_permission_denied')
        self.assertFalse(CareApproval.objects.exists())

    def test_premature_handoff_is_rejected(self):
        task = self.task()
        with patch.object(a,'decision',return_value=(json.dumps({'handoff':'policy'}),10,5)):
            a.run_one()
        task.refresh_from_db()
        self.assertEqual(task.error,'handoff_missing_order_facts')
        self.assertEqual(task.handoffs,{})

    def test_specialist_handoff_resume_does_not_repeat_order_work(self):
        task = self.task()
        first = [({'tool':'get_order_summary','arguments':{}},10,5),
            ({'tool':'get_shipment_status','arguments':{}},10,5), ({'handoff':'policy'},10,5)]
        with patch.object(t,'summary',wraps=t.summary) as summary, patch.object(t,'shipment_status',wraps=t.shipment_status) as shipments:
            with patch.object(a,'decision',side_effect=[(json.dumps(x),i,o) for x,i,o in first]+[TimeoutError('fixture failure')]):
                a.run_one()
            task.refresh_from_db()
            self.assertEqual((task.status,task.agent_role),('failed','policy'))
            self.assertIn('order_facts',task.handoffs)
            a.retry(task)
            remaining = [{'tool':'search_policy','arguments':{'query':'damaged returns'}},
                {'handoff':'coordinator'}, {'tool':'preview_return','arguments':{'line_id':self.line.pk,'quantity':1,'reason':'broken'}}]
            with patch.object(a,'decision',side_effect=[(json.dumps(x),10,5) for x in remaining]):
                a.run_one()
            self.assertEqual((summary.call_count,shipments.call_count),(1,1))
        task.refresh_from_db()
        self.assertEqual((task.status,task.agent_role),('awaiting_confirmation','coordinator'))
        self.assertEqual(task.events.filter(kind='agent_handoff').count(),2)

    def test_coordinator_cannot_preview_without_policy_evidence(self):
        task = self.at_coordinator(self.task())
        task.handoffs['policy_evidence']['citations']=[]
        task.save()
        command={'tool':'preview_return','arguments':{'line_id':self.line.pk,'quantity':1,'reason':'broken'}}
        with patch.object(a,'decision',return_value=(json.dumps(command),10,5)):
            a.run_one()
        task.refresh_from_db()
        self.assertEqual(task.error,'insufficient_policy_evidence')
        self.assertFalse(CareApproval.objects.exists())
        stale = self.at_coordinator(self.task('Please prepare again'))
        k.upsert('returns','New policy','Updated damaged return review terms','/store-information/',{'mode':'demo'})
        with patch.object(a,'decision',return_value=(json.dumps(command),10,5)):
            a.run_one()
        stale.refresh_from_db()
        self.assertEqual(stale.error,'insufficient_policy_evidence')
        self.assertFalse(CareApproval.objects.exists())

    # Value: protects=withdrawn products and inapplicable sources stay out of retrieval;
    # fails_when=index withdrawal or country/product filters regress; why_new=version tests omit these conditions;
    # seam=none; no_claim=real vector retrieval.
    def test_product_withdrawal_and_country_product_conditions(self):
        from oscar.core.loading import get_model
        Product = get_model('catalogue', 'Product')
        product_class = get_model('catalogue', 'ProductClass').objects.create(name='Policy test', slug='policy-test')
        product = Product.objects.create(title='Policy mug', description='Unique product evidence', product_class=product_class)
        self.line.product = product
        self.line.save(update_fields=['product'])
        country = get_model('address', 'Country').objects.create(iso_3166_1_a2='US', name='United States', printable_name='United States')
        self.order.shipping_address = get_model('order', 'ShippingAddress').objects.create(country=country)
        self.order.save(update_fields=['shipping_address'])
        self.session.order.refresh_from_db()
        k.sync_products()
        for key, conditions in [('allowed', {'countries':['US'], 'product_ids':[product.pk]}),
                ('wrong-country', {'countries':['GB']}), ('wrong-product', {'product_ids':[product.pk+1]})]:
            k.upsert(key, key, 'Specific policy', '/store-information/', dict(mode='demo', **conditions))
        keys = set(k.applicable(self.session).values_list('key', flat=True))
        self.assertIn('allowed', keys)
        self.assertIn('product:'+str(product.pk), keys)
        self.assertNotIn('wrong-country', keys)
        self.assertNotIn('wrong-product', keys)
        product.is_public = False
        product.save()
        k.sync_products()
        self.assertNotIn('product:'+str(product.pk), k.applicable(self.session).values_list('key', flat=True))

    # Value: protects=invalid retrieval provider data is rejected rather than cited;
    # fails_when=endpoint/vector/rerank/response guards disappear; why_new=existing HTTP test covers valid data;
    # seam=none; no_claim=actual provider acceptance or billing.
    def test_invalid_retrieval_provider_boundaries(self):
        for url in ['http://example.test/v1', 'https://user:secret@example.test/v1', 'https://example.test/v1?key=secret']:
            with self.subTest(url=url), self.assertRaises(ValueError):
                k.endpoint(url)
        self.cfg['dimensions'] = 3
        for vector in [[0.1], [0.1, float('nan'), 0.3], [0.1, 'bad', 0.3]]:
            with self.subTest(vector=vector), patch.object(k, 'provider_post', return_value={'data':[{'embedding':vector}]}):
                with self.assertRaises(ValueError):
                    k.embed('damaged mug')
        self.cfg['rerank'] = True
        with patch.object(k, 'provider_post', return_value={'results':[{'index':0}, {'index':0}]}):
            with self.assertRaisesRegex(ValueError, 'invalid_rerank'):
                k.search(self.session, 'damaged returns')
        with patch.object(k.requests, 'post') as post:
            post.return_value.content = b'x' * 2000001
            with self.assertRaisesRegex(ValueError, 'provider_response_too_large'):
                k.provider_post('https://example.test/v1', 'fixture-only', {})

    # Value: protects=retrieval failures and execution limits end without business writes;
    # fails_when=failed policy becomes an approval or query/context/time guards vanish;
    # why_new=existing provider-timeout test does not cover policy failure or these limits;
    # seam=none; no_claim=real-model decisions or concurrent workers.
    def test_policy_failure_and_execution_limits(self):
        task = self.task()
        task.agent_role = 'policy'
        task.save()
        commands = [{'tool':'search_policy','arguments':{'query':'damaged returns'}},
            {'handoff':'coordinator'}, {'answer':'Policy lookup failed; please contact staff.','citations':[]}]
        with patch.object(k, 'search', side_effect=ValueError('unavailable')), patch.object(a, 'decision',
                side_effect=[(json.dumps(row), 10, 5) for row in commands]):
            a.run_one()
        task.refresh_from_db()
        self.assertEqual(task.status, 'completed')
        self.assertTrue(task.handoffs['policy_evidence']['warning'])
        limited = self.task('Search limit')
        limited.agent_role = 'policy'
        limited.save()
        commands = [{'tool':'search_policy','arguments':{'query':query}} for query in ['returns','damage','delivery']]
        with patch.object(a, 'decision', side_effect=[(json.dumps(row), 10, 5) for row in commands]):
            a.run_one()
        limited.refresh_from_db()
        self.assertEqual(limited.error, 'policy_query_limit')
        context = self.task('Context limit')
        context.handoffs = {'oversized':'x'*60001}
        context.save()
        with patch.object(a, 'decision') as model:
            a.run_one()
        context.refresh_from_db()
        self.assertEqual(context.error, 'context_limit')
        self.assertFalse(model.called)
        timed = self.task('Wall clock limit')
        with patch.object(a.time, 'monotonic', side_effect=[0, 121]):
            a.run_one()
        timed.refresh_from_db()
        self.assertEqual(timed.error, 'task_timeout')
        self.assertFalse(CareApproval.objects.exists())

    # Value: protects=an old task resumes its own request even after newer conversations;
    # fails_when=the bounded history silently replaces the durable task input;
    # why_new=existing resume test has no later messages; seam=none;
    # no_claim=model comprehension of that request (decision is deterministic).
    def test_retry_retains_original_request_after_history_rollover(self):
        original = 'Original task: one ceramic mug was damaged.'
        task = self.at_coordinator(self.task(original))
        task.status = 'failed'
        task.save()
        CareMessage.objects.bulk_create([CareMessage(session=self.session, role='user',
            content='Later unrelated message '+str(index)) for index in range(12)])
        a.retry(task)
        observed = []
        def decide(payload, cfg):
            observed.append(payload)
            return json.dumps({'answer':'Please review the original damaged mug request.','citations':[]}), 10, 5
        with patch.object(a, 'decision', side_effect=decide):
            a.run_one()
        task.refresh_from_db()
        self.assertEqual(task.status, 'completed')
        self.assertEqual(observed[0]['request'], original)
        self.assertNotIn(original, [message['content'] for message in observed[0]['history']])
        self.assertFalse(CareApproval.objects.exists())
