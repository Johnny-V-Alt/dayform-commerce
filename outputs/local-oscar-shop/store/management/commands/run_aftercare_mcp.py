import os
import uuid
from django.core.management.base import BaseCommand, CommandError
from store.aftercare_mcp import build_server, invoke

class Command(BaseCommand):
    help = 'Authenticated local stdio MCP bridge. Cookie comes only from environment.'
    def add_arguments(self, parser):
        parser.add_argument('--session', type=uuid.UUID, required=True)
    def handle(self, *args, **options):
        key = os.environ.get('AFTERCARE_DJANGO_SESSION', '')
        if not key:
            raise CommandError('AFTERCARE_DJANGO_SESSION is required; never pass it as a CLI argument.')
        try:
            invoke(options['session'], key, 'get_order_summary', {})
        except Exception:
            raise CommandError('Session is invalid, expired or not authorized.') from None
        build_server(options['session'], key).run(transport='stdio')
