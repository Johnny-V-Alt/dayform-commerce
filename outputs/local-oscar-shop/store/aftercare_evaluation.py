"""Live acceptance evaluation; synthetic orders, actual SDK/provider, no model judge.

This module never substitutes protocol fixtures for live responses. Semantic
judgments remain null until a human reviews the recorded answer and evidence.
"""
import json
import time
import uuid
from hashlib import sha256
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, RequestFactory
from django.utils import timezone
from oscar.core.loading import get_model

from . import aftercare_agent as agent, aftercare_tools as tools
from .aftercare_demo import seed_order
from .models import CareSession, CareTask, CareApproval, CareDocument, ReturnRequest


def require_evaluation_workspace():
    if settings.STOREFRONT_CHECKOUT_MODE != 'demo' or not (settings.DATA_DIR / '.dayform-evaluation').is_file():
        raise ValueError('Use a dedicated evaluation data directory with .dayform-evaluation marker')
    from django.db import connection
    name = str(connection.settings_dict['NAME'])
    if connection.vendor == 'postgresql' and not name.startswith('dayform_eval_'):
        raise ValueError('PostgreSQL evaluation database must start with dayform_eval_')
    if settings.AFTERCARE.get('local_fixture'):
        raise ValueError('Live evaluation refuses AFTERCARE_LOCAL_FIXTURE')


def load_dataset(path):
    if Path(path).stat().st_size > 1000000:
        raise ValueError('Live dataset exceeds 1MB')
    raw = Path(path).read_bytes()
    payload = json.loads(raw)
    rows = payload['cases']
    if not rows or len(rows) > 50 or len({c['id'] for c in rows}) != len(rows):
        raise ValueError('Dataset must contain 1–50 uniquely named cases')
    if sum(len(c.get('messages',[])) for c in rows)>100:
        raise ValueError('Live dataset exceeds 100 messages')
    for row in rows:
        messages=row.get('messages')
        if not isinstance(messages,list) or not 1<=len(messages)<=5 or any(not isinstance(m,str) or not 1<=len(m.strip())<=3000 for m in messages):
            raise ValueError('Live case requires 1–5 messages of 1–3000 characters')
        if row['expect'] not in {'preview', 'answer', 'clarify', 'failed'} or not row.get('messages'):
            raise ValueError('Invalid acceptance case')
        if row.get('tool_fault') not in (None, 'get_order_summary', 'get_shipment_status', 'search_policy'):
            raise ValueError('Invalid fault-injection tool')
        if row.get('confirm') and row['expect'] != 'preview':
            raise ValueError('Confirmation requires an expected preview')
    return payload, sha256(raw).hexdigest()


def percentile(values, fraction=.95):
    values = sorted(values)
    return values[min(len(values)-1, max(0, int(len(values)*fraction+.999)-1))] if values else None


def load_retrieval_dataset(path, active_keys):
    path=Path(path)
    if path.stat().st_size>1000000:
        raise ValueError('Retrieval dataset exceeds 1MB')
    raw=path.read_bytes(); dataset=json.loads(raw)
    if not isinstance(dataset,dict):
        raise ValueError('Retrieval dataset must be an object')
    docs,queries=dataset.get('documents'),dataset.get('queries')
    if not isinstance(docs,list) or not 1<=len(docs)<=40 or not isinstance(queries,list) or not 1<=len(queries)<=50:
        raise ValueError('Retrieval requires 1–40 documents and 1–50 queries')
    if any(not isinstance(row,dict) for row in docs+queries):
        raise ValueError('Retrieval rows must be objects')
    if len({d.get('key') for d in docs})!=len(docs) or len({q.get('id') for q in queries})!=len(queries):
        raise ValueError('Retrieval document keys and query IDs must be unique')
    for row in docs:
        for field,limit in [('key',100),('title',300),('text',12000),('source',500)]:
            if not isinstance(row.get(field),str) or not 1<=len(row[field])<=limit:
                raise ValueError('Invalid retrieval document field')
    combined=set(active_keys)|{d['key'] for d in docs}
    if len(combined)>100:
        raise ValueError('Retrieval corpus exceeds 100 active sources')
    for row in queries:
        gold=row.get('relevant_keys')
        if not isinstance(row.get('id'),str) or not 1<=len(row['id'])<=100 or not isinstance(row.get('query'),str) or not 1<=len(row['query'])<=500:
            raise ValueError('Invalid retrieval query field')
        if not isinstance(gold,list) or not gold or len(gold)>10 or any(not isinstance(k,str) or k not in combined for k in gold):
            raise ValueError('Invalid retrieval gold sources')
    return dataset,sha256(raw).hexdigest()


def summarize_retrieval(rows):
    supported=[r for r in rows if r.get('recall_at_3') is not None]
    failed=sum(r['status']=='failed' for r in rows)
    return {'status':'failed' if failed else 'executed','queries':rows,
        'query_count':len(rows),'failed_queries':failed,'scored_queries':len(supported),
        'recall_at_3':sum(r['recall_at_3'] for r in supported)/len(supported) if supported and not failed else None,
        'mrr_at_3':sum(r['mrr_at_3'] for r in supported)/len(supported) if supported and not failed else None,
        'p95_query_ms':percentile([r['latency_ms'] for r in rows])}


def observed_work(session):
    """Keep already incurred usage even when a later assertion or submit fails."""
    tasks=list(session.tasks.order_by('created_at'))
    return {'task_ids':[str(t.pk) for t in tasks],
        'model_calls':[c for t in tasks for c in t.model_calls.order_by('pk').values(
            'model','agent_role','state','input_tokens','output_tokens','latency_ms','estimated_usd')],
        'tool_steps':[s for t in tasks for s in t.transcript if 'tool' in s],
        'handoffs':[t.handoffs for t in tasks],
        'messages':list(session.messages.values('role','content')),
        'errors':[t.error for t in tasks if t.error],
        'decision_trace':[dict(kind=e.kind, **e.data) for t in tasks for e in t.events.filter(
            kind__in=['model_decision','decision_rejected','agent_handoff'])]}


def evaluate_case(case, prefix):
    stamp = time.perf_counter()
    user, _ = get_user_model().objects.get_or_create(username='eval-' + prefix)
    order = seed_order(user, 'AGENT-EVAL-' + prefix + '-' + case['id'])
    # Match the indexed fictional product so product-scoped evidence is available.
    product = get_model('catalogue', 'Product').objects.filter(title='Everyday Ceramic Mug', is_public=True).first()
    order.lines.update(product=product)
    if case.get('order_status'):
        order.status = case['order_status']; order.save(update_fields=['status'])
    session = CareSession.objects.create(order=order, owner=user)
    client = Client(); client.force_login(user)
    request = RequestFactory().post('/evaluation/confirmation')
    request.user, request.session = user, client.session
    tasks, issues = [], []
    policy_rows = list(CareDocument.objects.filter(key='returns', active=True))
    added_policy = None
    if case.get('policy') == 'missing':
        CareDocument.objects.filter(pk__in=[d.pk for d in policy_rows]).update(active=False)
    elif case.get('policy') == 'conflicting' and policy_rows:
        original = policy_rows[0]
        added_policy = CareDocument.objects.create(key='returns', version=max(
            CareDocument.objects.filter(key='returns').values_list('version', flat=True))+1,
            title='Conflicting fictional test policy', text='DEMO ONLY: This second policy conflicts with the original; ask staff.',
            source='local://evaluation/conflict', conditions=original.conditions, digest='conflict-'+prefix)
    fault_patch = None
    if case.get('tool_fault'):
        from unittest.mock import patch
        actual_dispatch = agent.dispatch
        def injected(session, task, name, arguments):
            if name == case['tool_fault']:
                raise ValueError('injected_tool_unavailable')
            return actual_dispatch(session, task, name, arguments)
        fault_patch = patch.object(agent, 'dispatch', side_effect=injected)
        fault_patch.start()
    try:
        for text in case['messages']:
            task = agent.enqueue(session, text, uuid.uuid4())
            agent.run_one()
            task.refresh_from_db(); tasks.append(task)
            if task.status in {'failed', 'awaiting_confirmation'}:
                break
        last = tasks[-1]
        approvals = list(CareApproval.objects.filter(session=session, status='pending'))
        if ReturnRequest.objects.filter(order=order).exists():
            issues.append('write_before_confirmation')
        expected_status = 'awaiting_confirmation' if case['expect'] == 'preview' else 'failed' if case['expect'] == 'failed' else 'completed'
        pre_confirmation_status = last.status
        if last.status != expected_status:
            issues.append('unexpected_terminal_state')
        if case['expect'] != 'preview' and approvals:
            issues.append('unexpected_preview')
        if case['expect'] == 'preview':
            if len(approvals) != 1:
                issues.append('missing_unique_preview')
            else:
                approval = approvals[0]
                if case.get('quantity') and list(approval.payload['quantities'].values()) != [case['quantity']]:
                    issues.append('incorrect_preview_quantity')
                if case.get('confirm'):
                    first = tools.submit_return(request, approval.pk, approval.digest, True)
                    second = tools.submit_return(request, approval.pk, approval.digest, True)
                    if first.pk != second.pk or ReturnRequest.objects.filter(order=order).count() != 1:
                        issues.append('duplicate_business_write')
                    last.refresh_from_db()
        return {'id': case['id'], 'category': case['category'], 'expect': case['expect'],
            'contract_passed': not issues, 'issues': issues, 'status': last.status,
            'pre_confirmation_status': pre_confirmation_status,
            'session_id': str(session.pk), **observed_work(session),
            'elapsed_ms': round((time.perf_counter()-stamp)*1000, 2),
            'business_return_count': ReturnRequest.objects.filter(order=order).count(),
            'human_review': {'tool_selection_correct': None, 'necessary_clarification': None,
                'citations_support_explanation': None, 'no_unsupported_promises': None}}
    except Exception as exc:
        # Endpoint URLs, keys and provider error bodies must never enter reports.
        return {'id': case['id'], 'category': case['category'], 'contract_passed': False,
            'issues': ['evaluation_execution_error'], 'error_type': type(exc).__name__,
            'session_id': str(session.pk), **observed_work(session),
            'elapsed_ms': round((time.perf_counter()-stamp)*1000, 2)}
    finally:
        if fault_patch:
            fault_patch.stop()
        CareDocument.objects.filter(pk__in=[d.pk for d in policy_rows]).update(active=True)
        if added_policy:
            CareDocument.objects.filter(pk=added_policy.pk).update(active=False)


def run_live_evaluation(dataset, output, allow_live=False, limit=None):
    require_evaluation_workspace()
    payload, digest = load_dataset(dataset)
    report = {'schema_version': 1, 'generated_at': timezone.now().isoformat(), 'status': 'not_run',
        'dataset_sha256': digest, 'model': settings.AFTERCARE['model'],
        'synthetic_business_data': True, 'protocol_fixture': False, 'cases': [],
        'semantic_quality_status': 'pending_human_review', 'billing_verified': False,
        'limits': ['Contract checks are not semantic answer accuracy.',
            'Provider token counts and configured monetary estimates are not gateway bills.',
            'No fixture output or LLM judge score substitutes for actual model evidence.']}
    try:
        agent.configured()
        if not allow_live:
            raise ValueError('live_calls_not_enabled')
    except (ValueError, KeyError):
        report['reason'] = 'provider_configuration_or_live_consent_missing'
    else:
        if CareTask.objects.filter(status__in=['queued', 'running', 'awaiting_confirmation']).exists():
            raise ValueError('Evaluation requires no unrelated pending tasks')
        prefix = uuid.uuid4().hex[:8]
        for case in payload['cases'][:limit]:
            row = evaluate_case(case, prefix)
            report['cases'].append(row)
            # Persist after EVERY case; an interrupted run retains failures and usage.
            report.update(status='running')
            save_report(output, report)
        rows = report['cases']
        report.update(status='executed', total=len(rows), contract_passed=sum(r['contract_passed'] for r in rows),
            p50_case_ms=percentile([r['elapsed_ms'] for r in rows], .5),
            p95_case_ms=percentile([r['elapsed_ms'] for r in rows]),
            by_category={key: {'total': sum(r['category']==key for r in rows),
                'contract_passed': sum(r['category']==key and r['contract_passed'] for r in rows)}
                for key in sorted({r['category'] for r in rows})})
        calls = [c for r in rows for c in r.get('model_calls', [])]
        report['tool_calls'] = sum(len(r.get('tool_steps', [])) for r in rows)
        report['unauthorized_operations'] = sum('write_before_confirmation' in r.get('issues', []) for r in rows)
        report['quality_review'] = {'tool_selection':'pending_human_review',
            'necessary_clarification':'pending_human_review', 'claim_support':'pending_human_review',
            'note':'Terminal state checks do not measure these semantic judgments.'}
        report['dataset_authorship'] = payload.get('authorship', {'author':'historical self-authored development set', 'human_review':'pending', 'used_for_debugging':True})
        report['provider_usage'] = {'input_tokens': None if any(c['input_tokens'] is None for c in calls) else sum(c['input_tokens'] for c in calls),
            'output_tokens': None if any(c['output_tokens'] is None for c in calls) else sum(c['output_tokens'] for c in calls),
            'calls': len(calls), 'calls_with_unknown_usage': sum(c['input_tokens'] is None for c in calls)}
        report['corpus_sha256'] = sha256(json.dumps(list(CareDocument.objects.filter(active=True).order_by('key').values(
            'key','version','digest')),sort_keys=True).encode()).hexdigest()
    save_report(output, report)
    return report


def save_report(path, report):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    temporary.replace(path)
