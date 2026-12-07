from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from store.aftercare_evaluation import run_live_evaluation


class Command(BaseCommand):
    help = 'Run isolated real-provider acceptance tasks; no live customer data or refunds.'

    def add_arguments(self, parser):
        parser.add_argument('--dataset', type=Path, required=True)
        parser.add_argument('--output', type=Path, required=True)
        parser.add_argument('--allow-live', action='store_true')
        parser.add_argument('--limit', type=int)

    def handle(self, *args, **options):
        if options['limit'] is not None and not 1 <= options['limit'] <= 50:
            raise CommandError('limit must be 1–50')
        try:
            report = run_live_evaluation(options['dataset'], options['output'], options['allow_live'], options['limit'])
        except ValueError as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write(f"status={report['status']} contract_passed={report.get('contract_passed')} total={report.get('total')}")
        if report['status'] != 'executed':
            raise CommandError('Live evaluation not run; see sanitized report')
