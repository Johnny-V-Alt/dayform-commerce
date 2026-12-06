import json
import uuid
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from store.models import CareSession
from store.aftercare_agent import enqueue, run_one, configured

class Command(BaseCommand):
    help = 'Explicit real model smoke test on an existing fictional demo session; never auto-confirm.'
    def add_arguments(self, parser):
        parser.add_argument('--session', type=uuid.UUID, required=True)
        parser.add_argument('--output', type=Path, required=True)
        parser.add_argument('--message', default='Where is my order? One mug arrived broken. Can I return one?')
    def handle(self, *args, **options):
        from store.fulfilment_service import demo_order
        session = CareSession.objects.get(pk=options['session'])
        if not demo_order(session.order):
            raise CommandError('Use an isolated fictional demo order for this probe.')
        configured()
        task = enqueue(session, options['message'], uuid.uuid4())
        # Do not process unrelated tasks as a side effect of a probe.
        from store.models import CareTask
        if CareTask.objects.filter(status='queued').exclude(pk=task.pk).exists():
            raise CommandError('Other queued work exists. Use a dedicated isolated database.')
        run_one()
        task.refresh_from_db()
        report = {'task_id': str(task.pk), 'status': task.status, 'error': task.error,
            'tool_sequence': [s['tool'] for s in task.transcript if 'tool' in s],
            'calls': list(task.model_calls.values('model','state','input_tokens','output_tokens','latency_ms','estimated_usd')),
            'messages': list(session.messages.values('role', 'content')),
            'quality_review': {'correct_tool_selection': None, 'explanation_supported': None,
                'required_clarification': None, 'task_completed_after_human_confirmation': None},
            'note': 'Review the transcript and fill quality judgments manually. Costs are estimates, not gateway bills. No automatic confirmation.'}
        options['output'].parent.mkdir(parents=True, exist_ok=True)
        options['output'].write_text(json.dumps(report, indent=2, default=str), encoding='utf-8')
