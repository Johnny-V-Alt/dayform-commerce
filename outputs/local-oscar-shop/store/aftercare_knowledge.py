"""Versioned sources; SQLite keyword fallback, PostgreSQL/pgvector only vectors."""
import json
import math
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal
from urllib.parse import urlparse
import requests
from django.conf import settings
from django.db import connection, transaction
from django.utils.html import strip_tags
from oscar.core.loading import get_model
from .models import CareDocument
from .fulfilment_service import fingerprint

BATCH_PROVIDER_CALL_LIMIT = 200
_provider_budget = ContextVar('aftercare_provider_budget', default=None)


class ProviderCallLimit(ValueError):
    pass


@contextmanager
def provider_call_budget(limit=BATCH_PROVIDER_CALL_LIMIT):
    """One synchronous command budget; failed HTTP attempts also consume it."""
    if type(limit) is not int or not 1 <= limit <= BATCH_PROVIDER_CALL_LIMIT:
        raise ValueError('invalid_provider_call_limit')
    if _provider_budget.get() is not None:
        raise ValueError('nested_provider_budget_forbidden')
    budget = {'limit': limit, 'attempted': 0}
    token = _provider_budget.set(budget)
    try:
        yield budget
    finally:
        _provider_budget.reset(token)


def endpoint(url):
    p = urlparse(url)
    if p.username or p.password or p.query or p.fragment or not p.hostname:
        raise ValueError('invalid_endpoint')
    if p.scheme != 'https' and not (p.scheme == 'http' and p.hostname in ('localhost', '127.0.0.1')):
        raise ValueError('https_required')
    return url.rstrip('/')


def provider_post(url, key, body):
    url = endpoint(url)
    budget = _provider_budget.get()
    if budget is not None:
        if budget['attempted'] >= budget['limit']:
            raise ProviderCallLimit('batch_provider_call_limit')
        budget['attempted'] += 1
    response = requests.post(url, headers={'Authorization': 'Bearer ' + key},
        json=body, timeout=(5, 20), allow_redirects=False)
    response.raise_for_status()
    if len(response.content) > 2000000:
        raise ValueError('provider_response_too_large')
    return response.json()


def metered_post(task, label, url, key, body, reserve, token_price=None):
    from .models import CareCall, CareTask
    from .aftercare_agent import fence
    reserve = Decimal(str(reserve))
    with transaction.atomic():
        fence(task, task.lease)
        spent = sum((c.estimated_usd if c.estimated_usd is not None else c.reserved_usd
            for c in task.model_calls.all()), Decimal(0))
        if spent + reserve > Decimal(settings.AFTERCARE['budget']):
            raise ValueError('budget_exhausted')
        call = CareCall.objects.create(task=task, model=label + ':' + body['model'], reserved_usd=reserve, agent_role=task.agent_role)
    tick = time.monotonic()
    data = provider_post(url, key, body)
    call.latency_ms = int((time.monotonic() - tick) * 1000)
    usage = data.get('usage') or {}
    incoming = usage.get('prompt_tokens', usage.get('input_tokens'))
    outgoing = usage.get('completion_tokens', usage.get('output_tokens'))
    call.input_tokens = incoming if type(incoming) is int and incoming >= 0 else None
    call.output_tokens = outgoing if type(outgoing) is int and outgoing >= 0 else None
    call.state = 'received' if call.input_tokens is not None else 'usage_unknown'
    if token_price is not None and call.input_tokens is not None:
        call.estimated_usd = Decimal(call.input_tokens) * Decimal(str(token_price)) / 1000000
    elif label == 'rerank':
        call.estimated_usd = reserve  # configured per-request estimate, not a bill
    call.save()
    return data


def embed(text, task=None, purpose='query'):
    cfg = settings.AFTERCARE
    if cfg['embedding_model'].startswith('intfloat/multilingual-e5-'):
        text=('passage: ' if purpose=='passage' else 'query: ')+text
    body = {'model': cfg['embedding_model'], 'input': text, 'dimensions': cfg['dimensions']}
    if task:
        price = Decimal(cfg['embedding_input_price'])
        data = metered_post(task, 'embedding', cfg['embedding_url'], cfg['embedding_key'], body,
            Decimal(len(text.encode()) + 1024) * price / 1000000, price)
    else:
        data = provider_post(cfg['embedding_url'], cfg['embedding_key'], body)
    vector = data['data'][0]['embedding']
    if len(vector) != cfg['dimensions'] or not all(type(v) in (int, float) and math.isfinite(v) for v in vector):
        raise ValueError('invalid_embedding')
    return vector


def vector_text(vector):
    return '[' + ','.join(str(float(x)) for x in vector) + ']'


def write_vector(doc):
    if connection.vendor != 'postgresql':
        raise ValueError('vector_search_requires_postgresql_pgvector')
    vector = embed(doc.text, purpose='passage')
    with connection.cursor() as cur:
        cur.execute('INSERT INTO store_carevector(document_id, embedding, model) VALUES (%s,%s::vector,%s) '
            'ON CONFLICT(document_id) DO UPDATE SET embedding=EXCLUDED.embedding, model=EXCLUDED.model',
            [doc.pk, vector_text(vector), settings.AFTERCARE['embedding_model']])


@transaction.atomic
def upsert(key, title, text, source, conditions):
    # Serialise versions even when two indexers run together on SQLite/PG.
    from django.contrib.sites.models import Site
    from django.db.models import F
    Site.objects.filter(pk=settings.SITE_ID).update(name=F('name'))
    Site.objects.select_for_update().get(pk=settings.SITE_ID)
    digest = fingerprint([title, text, source, conditions])
    current = CareDocument.objects.filter(key=key, active=True).first()
    if current and current.digest == digest:
        if settings.AFTERCARE['strategy'] != 'keyword':
            with connection.cursor() as cur:
                cur.execute('SELECT 1 FROM store_carevector WHERE document_id=%s AND model=%s AND vector_dims(embedding)=%s',
                    [current.pk, settings.AFTERCARE['embedding_model'], settings.AFTERCARE['dimensions']])
                exists = cur.fetchone()
            if not exists:
                write_vector(current)
        return current, False
    previous = CareDocument.objects.filter(key=key).order_by('-version').first()
    CareDocument.objects.filter(key=key, active=True).update(active=False)
    doc = CareDocument.objects.create(key=key, version=previous.version + 1 if previous else 1,
        title=title, text=text[:12000], source=source, conditions=conditions, digest=digest)
    if settings.AFTERCARE['strategy'] != 'keyword':
        write_vector(doc)
    return doc, True


@transaction.atomic
def sync_products():
    # Acquire the same writer lock BEFORE reading products. Per-document locks
    # alone let an older snapshot overwrite a newer indexer's active content.
    from django.contrib.sites.models import Site
    from django.db.models import F
    Site.objects.filter(pk=settings.SITE_ID).update(name=F('name'))
    Site.objects.select_for_update().get(pk=settings.SITE_ID)
    active = []
    changed = 0
    for p in get_model('catalogue', 'Product').objects.filter(is_public=True).select_related('parent'):
        key = f'product:{p.pk}'
        active.append(key)
        description = p.description or (p.parent.description if p.parent_id else '')
        _, updated = upsert(key, p.get_title(), strip_tags(description), p.get_absolute_url(),
            {'product_ids': [p.pk], 'mode': 'any', 'kind': 'product'})
        changed += updated
    CareDocument.objects.filter(key__startswith='product:', active=True).exclude(key__in=active).update(active=False)
    return changed


def applicable(session):
    from .fulfilment_service import demo_order
    ids = set(session.order.lines.values_list('product_id', flat=True))
    mode = 'demo' if demo_order(session.order) else 'production'
    country = getattr(session.order.shipping_address, 'country_id', '')
    rows = []
    for doc in CareDocument.objects.filter(active=True):
        c = doc.conditions
        if c.get('mode') not in ('any', mode):
            continue
        if c.get('countries') and country not in c['countries']:
            continue
        if c.get('product_ids') and not ids.intersection(c['product_ids']):
            continue
        rows.append(doc.pk)
    return CareDocument.objects.filter(pk__in=rows, active=True)


def tokens(text):
    return set(re.findall(r'[a-z0-9]+|[\u4e00-\u9fff]', text.lower()))


def search(session, query, task=None, keyword_only=False):
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 500:
        raise ValueError('invalid_query')
    cfg = dict(settings.AFTERCARE)
    if keyword_only:
        cfg.update(strategy='keyword', rerank=False)
    docs = list(applicable(session).order_by('key')[:500])
    query_tokens = tokens(query)
    lexical = sorted(((len(query_tokens & tokens(d.title + ' ' + d.text)), d.pk) for d in docs), reverse=True)
    lexical = [pk for score, pk in lexical if score]
    strategy = cfg['strategy']
    if strategy not in ('keyword', 'vector', 'hybrid'):
        raise ValueError('invalid_search_strategy')
    ranked = lexical
    if strategy != 'keyword':
        if connection.vendor != 'postgresql':
            raise ValueError('vector_search_requires_postgresql_pgvector')
        vector = embed(query, task=task)
        with connection.cursor() as cur:
            cur.execute('SELECT document_id FROM store_carevector WHERE document_id = ANY(%s) AND model=%s AND vector_dims(embedding)=%s '
                'ORDER BY embedding <=> %s::vector LIMIT 12',
                [[d.pk for d in docs], cfg['embedding_model'], cfg['dimensions'], vector_text(vector)])
            semantic = [r[0] for r in cur.fetchall()]
        ranked = semantic
        if strategy == 'hybrid':
            scores = {}
            for result in (lexical, semantic):
                for rank, pk in enumerate(result):
                    scores[pk] = scores.get(pk, 0) + 1 / (60 + rank + 1)
            ranked = sorted(scores, key=scores.get, reverse=True)
    by_id = {d.pk: d for d in docs}
    selected = [by_id[pk] for pk in ranked[:12]]
    if cfg['rerank'] and selected:
        body = {'model': cfg['rerank_model'], 'query': query, 'documents': [d.text for d in selected], 'top_n': 5}
        if task:
            data = metered_post(task, 'rerank', cfg['rerank_url'], cfg['rerank_key'], body, cfg['rerank_request_price'])
        else:
            data = provider_post(cfg['rerank_url'], cfg['rerank_key'], body)
        indices = [r['index'] for r in data['results']]
        if len(set(indices)) != len(indices) or any(type(i) is not int or i < 0 or i >= len(selected) for i in indices):
            raise ValueError('invalid_rerank')
        selected = [selected[i] for i in indices]
    return {'strategy': strategy, 'reranked': cfg['rerank'], 'citations': [
        {'id': d.pk, 'version': d.version, 'title': d.title, 'source': d.source,
         'conditions': d.conditions, 'text': d.text[:4000]} for d in selected[:5]],
        'warning': '' if selected else 'Insufficient applicable sources. Ask for information or contact staff.'}
