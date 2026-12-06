import time
from django.core.management.base import BaseCommand
from store.aftercare_agent import run_one

class Command(BaseCommand):
    help = 'Run isolated order assistant tasks; --once processes at most one task.'
    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true')
    def handle(self, *args, **options):
        try:
            while True:
                worked = run_one()
                if options['once']:
                    return
                if not worked:
                    time.sleep(2)
        except KeyboardInterrupt:
            self.stdout.write('Worker stopped; expired leases require explicit retry.')
