import json
from pathlib import Path
from django.conf import settings
from oscar.core.loading import get_model
from django.core.management.base import BaseCommand, CommandError
from store.aftercare_knowledge import sync_products, upsert, provider_call_budget, ProviderCallLimit, BATCH_PROVIDER_CALL_LIMIT

class Command(BaseCommand):
    help = 'Incrementally index public products and an explicitly supplied policy JSON file.'
    def add_arguments(self, parser):
        parser.add_argument('--policies', type=Path)
    def handle(self, *args, **options):
        with provider_call_budget() as budget:
            try:
                self.index_sources(options)
            except ProviderCallLimit:
                raise CommandError('Indexing stopped at the 200-attempt provider limit; existing committed sources retained.') from None
            finally:
                self.stdout.write(f"provider_attempts={budget['attempted']} limit={budget['limit']}")

    def index_sources(self, options):
        rows=[]
        if options['policies']:
            if options['policies'].stat().st_size > 1000000:
                raise CommandError('Policy file exceeds 1MB')
            rows=json.loads(options['policies'].read_text(encoding='utf-8'))
            if not isinstance(rows,list) or len(rows)>100:
                raise CommandError('Policy file must contain at most 100 sources')
        # The product scan commits atomically. Refuse an oversized vector batch
        # BEFORE paid calls, so reaching the cap cannot roll back paid progress.
        if settings.AFTERCARE['strategy'] != 'keyword':
            products=get_model('catalogue','Product').objects.filter(is_public=True).count()
            if products+len(rows)>BATCH_PROVIDER_CALL_LIMIT:
                raise CommandError('Vector indexing supports at most 200 public products and policy sources per command; no provider calls made.')
        changed = sync_products()
        for row in rows:
            _, updated = upsert(**row)
            changed += updated
        self.stdout.write(f'{changed} changed sources; unchanged versions retained.')
