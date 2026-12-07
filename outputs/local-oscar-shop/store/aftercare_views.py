import json
import uuid
from django.db import transaction
from django.conf import settings
from django.http import JsonResponse, HttpResponseBadRequest, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from .models import CareSession, CareApproval, CareTask, CareMessage, CareEvent
from . import aftercare_tools as tools, aftercare_agent as agent
from .fulfilment_service import FulfilmentError
from .fulfilment_views import private as fulfilment_private


def private(response):
    response = fulfilment_private(response)
    # Keep same-origin form provenance for CSRF; suppress cross-origin referrers.
    # no-referrer can produce Origin:null on form POSTs in embedded browsers.
    response['Referrer-Policy'] = 'same-origin'
    return response


@never_cache
def start(request, number, verification=None):
    order = tools.authorize_order(request, number, verification)
    if request.method == 'POST':
        session = tools.session_for(request, number, verification)
        return redirect('care-session', pk=session.pk)
    if request.method != 'GET':
        return HttpResponseNotAllowed(['GET', 'POST'])
    return private(render(request, 'store/aftercare/start.html', {'order': order}))


@transaction.non_atomic_requests
@never_cache
def detail(request, pk):
    session = get_object_or_404(CareSession.objects.select_related('order', 'owner'), pk=pk)
    tools.check_session(request, session)
    tools.reconcile_previews(session)
    error = ''
    if request.method == 'POST':
        try:
            action = request.POST.get('action')
            if action == 'message':
                agent.enqueue(session, request.POST.get('message', ''), uuid.UUID(request.POST.get('request_id', '')))
            elif action in ('confirm', 'decline'):
                approval = get_object_or_404(CareApproval, pk=uuid.UUID(request.POST.get('approval_id', '')), session=session)
                if action == 'confirm':
                    claim = tools.submit_return(request, approval.pk, request.POST.get('digest', ''), request.POST.get('confirm') == 'yes')
                else:
                    with transaction.atomic():
                        if CareApproval.objects.filter(pk=approval.pk, status='pending').update(status='declined'):
                            CareTask.objects.filter(pk=approval.task_id, status='awaiting_confirmation').update(status='declined')
                            agent.event(approval.task, 'declined', {'approval_id': str(approval.pk)})
            elif action == 'retry':
                task = get_object_or_404(CareTask, pk=uuid.UUID(request.POST.get('task_id', '')), session=session)
                agent.retry(task)
            else:
                return HttpResponseBadRequest()
            return redirect('care-session', pk=pk)
        except (ValueError, FulfilmentError) as exc:
            error = str(exc)
    elif request.method != 'GET':
        return HttpResponseNotAllowed(['GET', 'POST'])
    tasks = list(session.tasks.order_by('created_at').prefetch_related('events', 'model_calls'))
    citations = {}
    for task in tasks:
        for step in task.transcript:
            for citation in step.get('result', {}).get('citations', []):
                citations[(citation['id'], citation['version'])] = citation
    approvals = list(CareApproval.objects.filter(session=session).order_by('created_at'))
    names = {str(line.pk): line.title for line in session.order.lines.all()}
    for approval in approvals:
        approval.preview_items = [{'title': names.get(pk, 'Unavailable order line'), 'quantity': qty}
            for pk, qty in approval.payload['quantities'].items()]
    return private(render(request, 'store/aftercare/session.html', {
        'care': session, 'chat': session.messages.order_by('pk'), 'tasks': tasks,
        'approvals': approvals, 'parcels': tools.shipment_status(session)['parcels'],
        'request_id': uuid.uuid4(), 'error': error,
        'citations': list(citations.values()),
        'fixture': settings.AFTERCARE['local_fixture'],
        'model_enabled': settings.AFTERCARE['enabled'],
        'busy': any(t.status in ('queued', 'running') for t in tasks),
        'can_message': not any(t.status in ('queued', 'running', 'awaiting_confirmation') for t in tasks),
    }))


@never_cache
def progress(request, pk):
    if request.method != 'GET':
        return HttpResponseNotAllowed(['GET'])
    session = get_object_or_404(CareSession.objects.select_related('order'), pk=pk)
    tools.check_session(request, session)
    rows = list(session.tasks.order_by('created_at').values('id', 'status', 'error', 'calls'))
    events = list(CareEvent.objects.filter(
        task__session=session).order_by('-pk').values('id', 'kind', 'data')[:100])[::-1]
    return private(JsonResponse({'tasks': rows, 'events': events,
        'busy': any(t['status'] in ('queued', 'running') for t in rows)}))
