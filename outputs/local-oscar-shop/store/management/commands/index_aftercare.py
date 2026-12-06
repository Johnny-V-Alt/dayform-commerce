import json
from pathlib import Path
from django.core.management.base import BaseCommand
from store.aftercare_knowledge import sync_products, upsert

class Command(BaseCommand):
    help = 'Incrementally index public products and an explicitly supplied policy JSON file.'
    def add_arguments(self, parser):
        parser.add_argument('--policies', type=Path)
    def handle(self, *args, **options):
        changed = sync_products()
        if options['policies']:
            for row in json.loads(options['policies'].read_text(encoding='utf-8')):
                _, updated = upsert(**row)
                changed += updated
        self.stdout.write(f'{changed} changed sources; unchanged versions retained.')
