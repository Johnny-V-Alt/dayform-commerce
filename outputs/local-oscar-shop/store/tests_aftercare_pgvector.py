"""Actual PostgreSQL SQL integration; fixed vectors do NOT measure semantic quality.

Run explicitly against shop.settings_aftercare_postgres. Ordinary SQLite suite skips.
"""
from copy import deepcopy
from unittest import skipUnless
from unittest.mock import patch
from django.conf import settings
from django.core.management import call_command
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import override_settings, TransactionTestCase
import threading
from oscar.core.loading import get_model
from .tests import IsolatedStoreTestCase
from .aftercare_demo import seed_order
from .models import CareSession, CareDocument
from . import aftercare_knowledge as knowledge


@skipUnless(connection.vendor=='postgresql','Requires actual PostgreSQL/pgvector')
class AftercarePgvectorTests(IsolatedStoreTestCase):
    def setUp(self):
        user=get_user_model().objects.create_user('vector-fixture')
        self.session=CareSession.objects.create(order=seed_order(user),owner=user)
        self.cfg=deepcopy(settings.AFTERCARE)
        self.cfg.update(strategy='vector',rerank=False,embedding_model='fixed-vector-sql-fixture',dimensions=3)
        with connection.cursor() as cursor:
            # Extensions belong to each DATABASE, not to the server. Django
            # creates a new test database, so provision it explicitly too.
            cursor.execute('CREATE EXTENSION IF NOT EXISTS vector')
            cursor.execute("SELECT extversion FROM pg_extension WHERE extname='vector'")
            self.assertIsNotNone(cursor.fetchone())
        call_command('provision_aftercare_vectors', verbosity=0)
        self.good=CareDocument.objects.create(key='test:vector-a',version=1,title='broken mug',text='damaged mug review',
            source='local://test/a',conditions={'mode':'demo'},digest='a')
        self.other=CareDocument.objects.create(key='test:vector-b',version=1,title='parcel tracking',text='stored parcel events',
            source='local://test/b',conditions={'mode':'demo'},digest='b')
        with connection.cursor() as cursor:
            for doc,vector in [(self.good,'[1,0,0]'),(self.other,'[0,1,0]')]:
                cursor.execute('INSERT INTO store_carevector(document_id,embedding,model) VALUES (%s,%s::vector,%s)',
                    [doc.pk,vector,self.cfg['embedding_model']])

    def test_cosine_order_and_inactive_filter_are_real_sql(self):
        with override_settings(AFTERCARE=self.cfg),patch.object(knowledge,'embed',return_value=[1,0,0]):
            result=knowledge.search(self.session,'damaged mug')
            self.assertEqual(result['citations'][0]['id'],self.good.pk)
            self.good.active=False; self.good.save(update_fields=['active'])
            result=knowledge.search(self.session,'damaged mug')
            self.assertNotIn(self.good.pk,[r['id'] for r in result['citations']])

    def test_embedding_model_mismatch_is_not_silently_reused(self):
        cfg={**self.cfg,'embedding_model':'different-fixture-model'}
        with override_settings(AFTERCARE=cfg),patch.object(knowledge,'embed',return_value=[1,0,0]):
            self.assertEqual(knowledge.search(self.session,'damaged mug')['citations'],[])

    def test_hybrid_ranks_actual_vector_and_lexical_candidates(self):
        with override_settings(AFTERCARE={**self.cfg,'strategy':'hybrid'}),patch.object(knowledge,'embed',return_value=[1,0,0]):
            result=knowledge.search(self.session,'damaged mug')
            self.assertEqual(result['strategy'],'hybrid')
            self.assertEqual(result['citations'][0]['id'],self.good.pk)


@skipUnless(connection.vendor=='postgresql','Requires actual PostgreSQL concurrency')
class AftercareIndexingConcurrencyTests(TransactionTestCase):
    def test_delayed_indexer_cannot_restore_old_product_snapshot(self):
        from django.contrib.sites.models import Site
        from django.db import connections
        Site.objects.get_or_create(pk=settings.SITE_ID, defaults={'domain':'test.local','name':'test'})
        Product, ProductClass = get_model('catalogue','Product'), get_model('catalogue','ProductClass')
        kind = ProductClass.objects.create(name='index-test',slug='index-test')
        Product.objects.bulk_create([Product(title='Mug',slug='mug',description='old product text',
            is_public=True,product_class=kind)])
        product = Product.objects.get(title='Mug')
        read_old, release_old, new_finished = threading.Event(), threading.Event(), threading.Event()
        errors = []
        original = knowledge.upsert

        def paused_upsert(*args,**kwargs):
            if threading.current_thread().name=='dayform-old-indexer':
                read_old.set()
                if not release_old.wait(5):
                    raise TimeoutError('test barrier expired')
            return original(*args,**kwargs)

        def run(new=False):
            try:
                knowledge.sync_products()
            except Exception as exc:
                errors.append(type(exc).__name__)
            finally:
                if new:
                    new_finished.set()
                connections.close_all()

        cfg={**settings.AFTERCARE,'strategy':'keyword'}
        with override_settings(AFTERCARE=cfg),patch.object(knowledge,'upsert',side_effect=paused_upsert):
            old=threading.Thread(target=run,name='dayform-old-indexer')
            newer=threading.Thread(target=run,kwargs={'new':True},name='dayform-new-indexer')
            old.start()
            try:
                self.assertTrue(read_old.wait(5))
                Product.objects.filter(pk=product.pk).update(description='fresh product text')
                newer.start()
                # Without the whole-run lock B finishes, then A overwrites B.
                # With it B waits until A releases, reads fresh data, and wins.
                new_finished.wait(.4)
            finally:
                release_old.set()
                old.join(8)
                if newer.ident is not None:
                    newer.join(8)
        self.assertFalse(old.is_alive() or newer.is_alive())
        self.assertEqual(errors,[])
        docs=CareDocument.objects.filter(key=f'product:{product.pk}',active=True)
        self.assertEqual(list(docs.values_list('text',flat=True)),['fresh product text'])
