"""Frozen-corpus ablation against actual PostgreSQL and configured providers."""
import json
import time
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.test import override_settings
from django.utils import timezone
from store.aftercare_evaluation import require_evaluation_workspace, summarize_retrieval, save_report, load_retrieval_dataset
from store.aftercare_knowledge import upsert, search, write_vector, provider_call_budget, ProviderCallLimit
from store.models import CareSession, CareDocument


class Command(BaseCommand):
    help = 'Compare keyword/vector/hybrid/hybrid+rerank on a frozen synthetic corpus using actual services.'

    def add_arguments(self, parser):
        parser.add_argument('--dataset', type=Path, required=True)
        parser.add_argument('--output', type=Path, required=True)
        parser.add_argument('--session', required=True)
        parser.add_argument('--allow-live', action='store_true')

    def handle(self, *args, **options):
        with provider_call_budget() as budget:
            try:
                self.run_benchmark(options,budget)
            except ProviderCallLimit:
                raise CommandError('Retrieval stopped at the 200-attempt provider limit.') from None

    def run_benchmark(self, options, budget):
        require_evaluation_workspace()
        if connection.vendor != 'postgresql':
            raise CommandError('Real retrieval comparison requires PostgreSQL/pgvector')
        if not options['allow_live']:
            raise CommandError('Explicit --allow-live required for embedding and rerank calls')
        try:
            dataset,digest=load_retrieval_dataset(options['dataset'],CareDocument.objects.filter(active=True).values_list('key',flat=True))
        except (ValueError,TypeError,KeyError):
            raise CommandError('Invalid or oversized retrieval dataset/corpus; no provider calls made.') from None
        session = CareSession.objects.select_related('order').get(pk=options['session'])
        cfg = deepcopy(settings.AFTERCARE)
        if not cfg['embedding_url'] or not cfg['embedding_model']:
            raise CommandError('Embedding provider not configured; no fabricated vectors will be used')
        report = {'generated_at': timezone.now().isoformat(), 'status':'running',
            'dataset_sha256':digest, 'embedding_model':cfg['embedding_model'],
            'rerank_model':cfg['rerank_model'], 'synthetic_corpus':True,
            'database':'postgresql', 'billing_verified':False, 'modes':{},
            'provider_attempt_limit':budget['limit'],
            'limits':['Fixed synthetic benchmark, not an independent production holdout.',
                'Recall/MRR measure document retrieval, not answer correctness.',
                'Corpus indexing is outside query latency; per-query network latency is included.']}
        with connection.cursor() as cursor:
            cursor.execute("SELECT extversion FROM pg_extension WHERE extname='vector'")
            version = cursor.fetchone()
        if not version:
            raise CommandError('pgvector extension not installed')
        report['pgvector_version']=version[0]
        save_report(options['output'],report)
        try:
            self.index_corpus(dataset,cfg)
        except Exception as exc:
            report.update(status='failed',error_type=type(exc).__name__,provider_calls_attempted=budget['attempted'])
            save_report(options['output'],report)
            raise CommandError('Corpus indexing failed; sanitized partial report retained.') from None
        report['corpus_sha256']=sha256(json.dumps(list(CareDocument.objects.filter(active=True).order_by('key').values(
            'key','version','digest')),sort_keys=True).encode()).hexdigest()
        self.compare_queries(dataset,session,cfg,report,options,budget)

    def index_corpus(self,dataset,cfg):
        with override_settings(AFTERCARE={**cfg,'strategy':'vector','rerank':False}):
            for row in dataset['documents']:
                upsert(row['key'], row['title'], row['text'], row['source'], {'mode':'demo','kind':'evaluation'})
            # Include existing policy/product sources in the same vector corpus.
            for doc in CareDocument.objects.filter(active=True):
                with connection.cursor() as cursor:
                    cursor.execute('SELECT 1 FROM store_carevector WHERE document_id=%s AND model=%s AND vector_dims(embedding)=%s',
                        [doc.pk,cfg['embedding_model'],cfg['dimensions']])
                    present=cursor.fetchone()
                if not present:
                    write_vector(doc)
    def compare_queries(self,dataset,session,cfg,report,options,budget):
        for label, strategy, rerank in [('keyword','keyword',False),('vector','vector',False),
                                       ('hybrid','hybrid',False),('hybrid_rerank','hybrid',True)]:
            if rerank and (not cfg['rerank_url'] or not cfg['rerank_model']):
                report['modes'][label]={'status':'not_run','reason':'rerank_provider_not_configured'}
                save_report(options['output'],report); continue
            rows=[]
            with override_settings(AFTERCARE={**cfg,'strategy':strategy,'rerank':rerank}):
                for case in dataset['queries']:
                    tick=time.perf_counter()
                    try:
                        result=search(session,case['query'])
                        found=[CareDocument.objects.get(pk=c['id']).key for c in result['citations']]
                        gold=set(case['relevant_keys'])
                        rank=next((i+1 for i,k in enumerate(found[:3]) if k in gold),None)
                        rows.append({'id':case['id'],'query':case['query'],'expected_keys':sorted(gold),
                            'retrieved_keys':found,'recall_at_3':len(gold & set(found[:3]))/len(gold) if gold else None,
                            'mrr_at_3':1/rank if rank else 0.0 if gold else None,
                            'latency_ms':round((time.perf_counter()-tick)*1000,3), 'status':'executed'})
                    except Exception as exc:
                        rows.append({'id':case['id'],'status':'failed','error_type':type(exc).__name__,
                            'latency_ms':round((time.perf_counter()-tick)*1000,3)})
            report['modes'][label]=summarize_retrieval(rows)
            report['provider_calls_attempted']=budget['attempted']
            # Never silently turn an unavailable vector or rerank service into keyword results.
            save_report(options['output'],report)
        report['status']='executed' if all(m['status']=='executed' for m in report['modes'].values()) else 'incomplete'
        save_report(options['output'],report)
        self.stdout.write(f"status={report['status']} modes={len(report['modes'])}")
        if report['status']!='executed':
            raise CommandError('Retrieval comparison incomplete; inspect retained per-query failures.')
