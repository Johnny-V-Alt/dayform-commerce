"""Reproducible contract report; no manufactured model quality scores."""
import json
import time
import unittest
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.test.runner import DiscoverRunner


class Command(BaseCommand):
    help = 'Run deterministic aftercare contracts against a disposable test DB and write actual results.'
    def add_arguments(self, parser):
        parser.add_argument('--output', type=Path, required=True)
        parser.add_argument('--all-store', action='store_true')
    def handle(self, *args, **options):
        rows = []
        class Result(unittest.TextTestResult):
            def startTest(self, test):
                self.tick = time.monotonic()
                super().startTest(test)
            def addSuccess(self, test):
                rows.append({'test': test.id(), 'outcome': 'passed', 'latency_ms': round((time.monotonic()-self.tick)*1000, 2)})
                super().addSuccess(test)
            def addFailure(self, test, err):
                rows.append({'test': test.id(), 'outcome': 'failed'})
                super().addFailure(test, err)
            def addError(self, test, err):
                rows.append({'test': test.id(), 'outcome': 'error'})
                super().addError(test, err)
            def addSkip(self, test, reason):
                rows.append({'test': test.id(), 'outcome': 'skipped', 'reason': str(reason)[:200]})
                super().addSkip(test, reason)
        class Runner(DiscoverRunner):
            def get_resultclass(self):
                return Result
        tick = time.monotonic()
        failures = Runner(verbosity=1, interactive=False).run_tests(
            ['store'] if options['all_store'] else ['store.tests_aftercare'])
        result = {'kind': 'deterministic contracts + local HTTP SDK fixtures',
            'real_model_quality_evaluated': False, 'external_billing_verified': False,
            'elapsed_seconds': round(time.monotonic()-tick, 3), 'tests': rows,
            'failures': failures, 'passed': sum(r['outcome']=='passed' for r in rows),
            'skipped': sum(r['outcome']=='skipped' for r in rows), 'total': len(rows)}
        options['output'].parent.mkdir(parents=True, exist_ok=True)
        options['output'].write_text(json.dumps(result, indent=2), encoding='utf-8')
        if failures:
            raise CommandError('Contract failures; inspect the generated report and test output.')
