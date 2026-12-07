import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.test import override_settings

from .tests import IsolatedStoreTestCase
from .tests_aftercare import fixture_server, policies
from .aftercare_evaluation import load_dataset, percentile, require_evaluation_workspace, run_live_evaluation, summarize_retrieval
from .aftercare_evaluation import load_retrieval_dataset
from .models import CareDocument, ReturnRequest, CareCall


class AftercareEvaluationTests(IsolatedStoreTestCase):
    def setUp(self):
        self.directory=TemporaryDirectory(prefix='dayform-evaluation-test-')
        self.addCleanup(self.directory.cleanup)
        self.workspace=Path(self.directory.name)
        cfg=deepcopy(settings.AFTERCARE)
        cfg.update(enabled=True,local_fixture=False,model='local-fixture',api_key='fixture-only',base_url='http://127.0.0.1:9999/v1',
            input_price='0.15',output_price='0.60',strategy='keyword',rerank=False)
        self.cfg=cfg
        self.override=override_settings(DATA_DIR=self.workspace,AFTERCARE=cfg)
        self.override.enable(); self.addCleanup(self.override.disable)
        policies()

    def dataset(self,**changes):
        row={'id':'one','category':'return','messages':['One mug arrived broken. Return one.'],
            'expect':'preview','quantity':1,'confirm':True,**changes}
        path=self.workspace/'cases.json'
        path.write_text(json.dumps({'cases':[row]}),encoding='utf-8')
        return path

    def test_refuses_ordinary_data_workspace(self):
        with self.assertRaisesRegex(ValueError,'dedicated evaluation'):
            require_evaluation_workspace()

    def test_refuses_declared_protocol_fixture_as_live(self):
        (self.workspace/'.dayform-evaluation').touch()
        with override_settings(AFTERCARE={**self.cfg,'local_fixture':True}):
            with self.assertRaisesRegex(ValueError,'LOCAL_FIXTURE'):
                require_evaluation_workspace()

    def test_no_live_consent_writes_not_run_report_without_http(self):
        (self.workspace/'.dayform-evaluation').touch()
        with patch('store.aftercare_agent.decision',side_effect=AssertionError('Must not invoke model')):
            report=run_live_evaluation(self.dataset(),self.workspace/'report.json')
        self.assertEqual(report['status'],'not_run')
        self.assertEqual(report['cases'],[])

    def test_duplicate_dataset_ids_rejected(self):
        path=self.dataset(); payload=json.loads(path.read_text())
        payload['cases']*=2; path.write_text(json.dumps(payload))
        with self.assertRaisesRegex(ValueError,'uniquely named'):
            load_dataset(path)

    def test_batch_budget_counts_failed_attempts_before_network(self):
        from . import aftercare_knowledge as knowledge
        with patch.object(knowledge.requests,'post',side_effect=TimeoutError('fixture timeout')) as post:
            with knowledge.provider_call_budget(2) as budget:
                for _ in range(2):
                    with self.assertRaises(TimeoutError):
                        knowledge.provider_post('http://127.0.0.1:9/embeddings','fixture',{})
                with self.assertRaises(knowledge.ProviderCallLimit):
                    knowledge.provider_post('http://127.0.0.1:9/embeddings','fixture',{})
                self.assertEqual((post.call_count,budget['attempted']),(2,2))
            # A completed command must not leak its exhausted context to another.
            with knowledge.provider_call_budget(1) as budget:
                with self.assertRaises(TimeoutError):
                    knowledge.provider_post('http://127.0.0.1:9/embeddings','fixture',{})
                self.assertEqual(budget['attempted'],1)

    def test_both_batch_commands_enforce_shared_provider_boundary(self):
        from django.core.management.base import CommandError
        from . import aftercare_knowledge as knowledge
        from .management.commands.index_aftercare import Command as Index
        from .management.commands.evaluate_aftercare_retrieval import Command as Retrieval
        def requests_until_limit(*args):
            for _ in range(knowledge.BATCH_PROVIDER_CALL_LIMIT+1):
                knowledge.provider_post('http://127.0.0.1:9/embeddings','fixture',{})
        for command,method in [(Index(),'index_sources'),(Retrieval(),'run_benchmark')]:
            with self.subTest(command=type(command).__module__),patch.object(command,method,side_effect=requests_until_limit),patch.object(knowledge.requests,'post') as post:
                with self.assertRaises(CommandError):
                    command.handle()
                self.assertEqual(post.call_count,knowledge.BATCH_PROVIDER_CALL_LIMIT)

    def test_index_preflight_rejects_201_products_without_paid_calls(self):
        from io import StringIO
        from django.core.management import call_command
        from django.core.management.base import CommandError
        from oscar.core.loading import get_model
        from . import aftercare_knowledge as knowledge
        Product,Kind=get_model('catalogue','Product'),get_model('catalogue','ProductClass')
        kind=Kind.objects.create(name='Budget test',slug='budget-test')
        Product.objects.bulk_create([Product(title=f'Budget product {i}',slug=f'budget-{i}',
            is_public=True,product_class=kind) for i in range(201)])
        before=CareDocument.objects.count()
        with override_settings(AFTERCARE={**self.cfg,'strategy':'vector'}),patch.object(knowledge.requests,'post') as post:
            with self.assertRaisesRegex(CommandError,'at most 200'):
                call_command('index_aftercare',stdout=StringIO())
            self.assertEqual(post.call_count,0)
        self.assertEqual(CareDocument.objects.count(),before)

    def test_retrieval_preflight_rejects_oversized_inputs(self):
        original=json.loads((settings.BASE_DIR/'eval/retrieval-benchmark.json').read_text(encoding='utf-8'))
        path=self.workspace/'retrieval.json'
        path.write_text(json.dumps(original),encoding='utf-8')
        self.assertEqual(len(load_retrieval_dataset(path,[])[0]['queries']),24)
        cases=[]
        too_many=deepcopy(original);too_many['queries']*=3;cases.append((too_many,[]))
        long_query=deepcopy(original);long_query['queries'][0]['query']='x'*501;cases.append((long_query,[]))
        cases.append((original,[f'foreign:{i}' for i in range(101)]))
        for dataset,active in cases:
            path.write_text(json.dumps(dataset),encoding='utf-8')
            with self.assertRaises(ValueError):
                load_retrieval_dataset(path,active)
        path.write_text(' '*1000001,encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'1MB'):
            load_retrieval_dataset(path,[])

    def test_sdk_fixture_validates_report_and_replayed_confirmation_not_model_quality(self):
        (self.workspace/'.dayform-evaluation').touch()
        server=fixture_server()
        try:
            cfg={**self.cfg,'base_url':f'http://127.0.0.1:{server.server_port}/v1'}
            with override_settings(AFTERCARE=cfg):
                report=run_live_evaluation(self.dataset(),self.workspace/'report.json',True)
        finally:
            server.shutdown(); server.server_close()
        self.assertEqual(report['status'],'executed')
        self.assertEqual(report['contract_passed'],1)
        self.assertEqual(report['cases'][0]['pre_confirmation_status'],'awaiting_confirmation')
        self.assertEqual(report['cases'][0]['status'],'completed')
        self.assertEqual(ReturnRequest.objects.count(),1)
        self.assertGreater(report['provider_usage']['calls'],0)
        self.assertEqual(report['semantic_quality_status'],'pending_human_review')
        self.assertIsNone(report['cases'][0]['human_review']['citations_support_explanation'])

    def test_failed_case_restores_missing_policy_and_does_not_leak_provider_error(self):
        (self.workspace/'.dayform-evaluation').touch()
        count=CareDocument.objects.filter(key='returns',active=True).count()
        with patch('store.aftercare_agent.run_one',side_effect=RuntimeError('private-key-must-not-be-saved')):
            report=run_live_evaluation(self.dataset(policy='missing',expect='clarify',confirm=False),self.workspace/'report.json',True)
        self.assertFalse(report['cases'][0]['contract_passed'])
        self.assertEqual(CareDocument.objects.filter(key='returns',active=True).count(),count)
        self.assertNotIn('private-key-must-not-be-saved',(self.workspace/'report.json').read_text())

    def test_percentile_and_shared_datasets(self):
        self.assertIsNone(percentile([]))
        self.assertEqual(percentile(list(range(1,101))),95)
        payload,_=load_dataset(settings.BASE_DIR/'eval/live-agent-cases.json')
        self.assertEqual(len(payload['cases']),30)
        retrieval=json.loads((settings.BASE_DIR/'eval/retrieval-benchmark.json').read_text())
        keys={d['key'] for d in retrieval['documents']}
        self.assertTrue(all(set(q['relevant_keys'])<=keys for q in retrieval['queries']))

    def test_retrieval_errors_are_retained_and_do_not_inflate_quality(self):
        result=summarize_retrieval([
            {'id':'good','status':'executed','recall_at_3':1.0,'mrr_at_3':1.0,'latency_ms':5},
            {'id':'timeout','status':'failed','latency_ms':20000}])
        self.assertEqual(result['query_count'],2)
        self.assertEqual(result['failed_queries'],1)
        self.assertIsNone(result['recall_at_3'])
        self.assertIsNone(result['mrr_at_3'])
        self.assertEqual(result['p95_query_ms'],20000)

    def test_failure_after_incurred_call_keeps_usage_without_provider_error_text(self):
        (self.workspace/'.dayform-evaluation').touch()
        def incurred_then_fail():
            from .models import CareTask
            task=CareTask.objects.get(status='queued')
            CareCall.objects.create(task=task,model='fixture-not-real',reserved_usd='0.01',
                input_tokens=37,output_tokens=11,state='received')
            raise RuntimeError('private-provider-error-must-not-be-saved')
        with patch('store.aftercare_agent.run_one',side_effect=incurred_then_fail):
            report=run_live_evaluation(self.dataset(confirm=False),self.workspace/'usage.json',True)
        self.assertEqual(report['provider_usage']['input_tokens'],37)
        self.assertEqual(report['provider_usage']['output_tokens'],11)
        self.assertFalse(report['cases'][0]['contract_passed'])
        self.assertNotIn('private-provider-error',(self.workspace/'usage.json').read_text())

    def test_live_message_and_file_bounds(self):
        path=self.dataset(messages=['x']*6)
        with self.assertRaises(ValueError): load_dataset(path)
        path.write_text(json.dumps({'cases':[{'id':str(i),'expect':'answer','messages':['x']*3} for i in range(34)]}))
        with self.assertRaises(ValueError): load_dataset(path)
        path.write_text(' '*1000001)
        with self.assertRaises(ValueError): load_dataset(path)

    def test_missing_prices_fail_closed_and_explicit_local_zero_is_allowed(self):
        from .aftercare_agent import configured
        with override_settings(AFTERCARE={**self.cfg,'input_price':None}):
            with self.assertRaisesRegex(ValueError,'invalid_budget'): configured()
        with override_settings(AFTERCARE={**self.cfg,'input_price':'0','output_price':'0'}):
            self.assertEqual(configured()['input_price'],'0')

    def test_seed_index_failure_rolls_back_and_retry_creates_private_login(self):
        from django.core.management import call_command
        from django.contrib.auth import get_user_model
        from .management.commands import seed_aftercare_demo as seed
        from io import StringIO
        path=self.workspace/'aftercare-demo-login.json'
        with patch.object(seed,'call_command',side_effect=RuntimeError('synthetic index failure')):
            with self.assertRaises(RuntimeError): call_command('seed_aftercare_demo',stdout=StringIO())
        self.assertFalse(path.exists())
        self.assertFalse(get_user_model().objects.filter(username='care-demo').exists())
        with patch.object(seed,'call_command') as index:
            call_command('seed_aftercare_demo',stdout=StringIO())
            self.assertTrue(path.exists())
            import os,stat
            if os.name=='posix': self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
            call_command('seed_aftercare_demo',stdout=StringIO())
            self.assertEqual(index.call_count,2)
