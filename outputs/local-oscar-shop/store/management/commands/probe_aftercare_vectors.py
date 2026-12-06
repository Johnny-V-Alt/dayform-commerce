import json
import uuid
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from store.models import CareSession
from store.aftercare_knowledge import upsert, search

class Command(BaseCommand):
    help = 'Real PostgreSQL/embedding smoke test on a demo session; rolls back the probe document.'
    def add_arguments(self, parser):
        parser.add_argument('--session', type=uuid.UUID, required=True)
    def handle(self, *args, **options):
        from store.fulfilment_service import demo_order
        session = CareSession.objects.select_related('order').get(pk=options['session'])
        if connection.vendor != 'postgresql' or settings.AFTERCARE['strategy'] not in ('vector', 'hybrid') or not demo_order(session.order):
            raise CommandError('Requires isolated PostgreSQL + vector/hybrid configuration and a demo session.')
        with transaction.atomic():
            doc, _ = upsert('probe:'+uuid.uuid4().hex, 'Vector connection probe',
                'Damaged ceramic cup return review. Wait for staff approval.', '/store-information/', {'mode':'demo'})
            with connection.cursor() as cur:
                cur.execute('SELECT vector_dims(embedding), embedding <=> embedding FROM store_carevector WHERE document_id=%s', [doc.pk])
                dims, distance = cur.fetchone()
            result = search(session, 'Damaged ceramic cup return review. Wait for staff approval.')
            self.stdout.write(json.dumps({'dimensions': dims, 'self_distance': distance,
                'strategy': result['strategy'], 'reranked': result['reranked'],
                'probe_retrieved': any(c['id']==doc.pk for c in result['citations']),
                'note': 'Actual provider calls; token/billing verification remains provider-specific. Probe row rolled back.'}))
            transaction.set_rollback(True)
