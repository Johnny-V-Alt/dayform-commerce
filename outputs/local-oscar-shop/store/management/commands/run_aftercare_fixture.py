"""Opt-in developer fixture: no external provider and no model-quality claim."""
import time
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.test import override_settings
from store.aftercare_agent import run_one

class Command(BaseCommand):
    help = 'LOCAL SCRIPTED HTTP FIXTURE ONLY; use an isolated demo database.'
    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true')
    def handle(self, *args, **options):
        if settings.STOREFRONT_CHECKOUT_MODE != 'demo' or not settings.AFTERCARE['local_fixture']:
            raise CommandError('Explicit AFTERCARE_LOCAL_FIXTURE=1 and demo settings are required.')
        from store.tests_aftercare import fixture_server
        server = fixture_server()
        cfg = dict(settings.AFTERCARE, enabled=True, model='local-fixture', api_key='local-fixture-only',
            base_url=f'http://127.0.0.1:{server.server_port}/v1', input_price='0.15', output_price='0.60',
            strategy='keyword', rerank=False)
        self.stdout.write('LOCAL SCRIPTED HTTP FIXTURE. Does not demonstrate real AI quality or billing.')
        try:
            with override_settings(AFTERCARE=cfg):
                while True:
                    worked = run_one()
                    if options['once']:
                        return
                    if not worked:
                        time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            server.shutdown()
            server.server_close()
