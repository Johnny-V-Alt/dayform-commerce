"""Server-bound identity and a narrow adapter over Oscar fulfilment services."""
import uuid
from datetime import timedelta
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F
from django.http import Http404
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from oscar.core.loading import get_model
from . import fulfilment_service as fulfilment
from .models import CareSession, CareApproval


def authorize_order(request, number, verification=None):
    order = get_model('order', 'Order').objects.filter(number=number).first()
    if not order:
        raise Http404
    owner = request.user.is_authenticated and order.user_id == request.user.pk
    if not owner and not (verification and constant_time_compare(verification, order.verification_hash())):
        raise Http404
    return order


def session_for(request, number, verification=None):
    order = authorize_order(request, number, verification)
    if not request.session.session_key:
        request.session.create()
    owner = request.user if request.user.is_authenticated else None
    return CareSession.objects.create(order=order, owner=owner,
        guest_session='' if owner else request.session.session_key)


def check_session(request, session):
    # Identity is never taken from a prompt or tool argument. Guest capability
    # is redeemed into a server session, not echoed to the model/MCP client.
    if session.owner_id:
        if not request.user.is_authenticated or session.owner_id != request.user.pk:
            raise PermissionDenied
        if session.order.user_id not in (None, request.user.pk):
            raise PermissionDenied
    elif not request.session.session_key or session.guest_session != request.session.session_key:
        raise PermissionDenied


def summary(session):
    order = session.order
    return {'number': order.number, 'status': order.status, 'currency': order.currency,
        'total': str(order.total_incl_tax), 'lines': [
            {'line_id': r['line'].pk, 'title': r['line'].title, 'sku': r['line'].partner_sku,
             'quantity': r['line'].quantity, 'return_available': r['return_available']}
            for r in fulfilment.line_overview(order)]}


def shipment_status(session):
    return {'parcels': [{'id': str(p.pk), 'carrier': p.get_carrier_display(),
        'tracking_number': p.tracking_number, 'status': p.status,
        'updated_at': (p.provider_updated_at or p.created_at).isoformat(),
        'source': 'stored carrier/store update; not a live carrier poll',
        'items': [{'line_id': q.line_id, 'quantity': q.quantity} for q in p.event.line_quantities.all()]}
        for p in session.order.fulfilment_shipments.all()]}


def validated_payload(session, line_id, quantity, reason):
    if session.order.status not in {'Partially shipped', 'Shipped', 'Complete'}:
        raise fulfilment.FulfilmentError('The current order state requires staff review before a return can be requested.')
    if type(line_id) is not int or type(quantity) is not int or quantity < 1:
        raise fulfilment.FulfilmentError('Choose a positive integer quantity and an order line.')
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise fulfilment.FulfilmentError('Explain the damage or other return reason (1–500 characters).')
    rows = {r['line'].pk: r for r in fulfilment.line_overview(session.order)}
    if line_id not in rows or quantity > rows[line_id]['return_available']:
        raise fulfilment.FulfilmentError('This item or return quantity is unavailable; ask store staff.')
    return {'order_id': session.order_id, 'quantities': {str(line_id): quantity}, 'reason': reason.strip()}


def current_policy(session):
    from .aftercare_knowledge import applicable
    docs = list(applicable(session).filter(key='returns'))
    if len(docs) != 1:
        raise fulfilment.FulfilmentError('Returns policy is missing, conflicting or not applicable. Contact staff.')
    return docs[0]


@transaction.atomic
def preview_return(session, task, line_id, quantity, reason):
    fulfilment.locked_order(session.order_id)
    payload = validated_payload(session, line_id, quantity, reason)
    policy = current_policy(session)
    digest = fulfilment.fingerprint(payload)
    existing = CareApproval.objects.filter(task=task, digest=digest, policy_digest=policy.digest,
        status='pending', expires_at__gt=timezone.now()).first()
    if not existing:
        CareApproval.objects.filter(session=session, status='pending').update(status='superseded')
        existing = CareApproval.objects.create(session=session, task=task, order=session.order,
            actor=session.owner, payload=payload, digest=digest, policy_digest=policy.digest,
            expires_at=timezone.now() + timedelta(hours=24))
    return {'approval_id': str(existing.pk), 'digest': digest, 'request_id': str(existing.request_id),
            'item': session.order.lines.get(pk=line_id).title, 'quantity': quantity, 'reason': payload['reason'],
            'policy': {'id': policy.pk, 'version': policy.version, 'source': policy.source},
            'next': 'Review and explicitly confirm in the page. This requests review, not a refund.'}


@transaction.atomic
def submit_return(request, approval_id, digest, confirm):
    ref = CareApproval.objects.select_related('session__order', 'session__owner').get(pk=approval_id)
    ref.session.order = fulfilment.locked_order(ref.order_id)
    check_session(request, ref.session)
    approval = CareApproval.objects.select_for_update().get(pk=ref.pk)
    if not confirm or not constant_time_compare(approval.digest, digest):
        raise fulfilment.FulfilmentError('Explicit confirmation of the unchanged preview is required.')
    if approval.status == 'submitted':
        return approval.result
    if approval.status != 'pending' or approval.expires_at <= timezone.now():
        raise fulfilment.FulfilmentError('Preview is no longer current; create a new preview.')
    if current_policy(ref.session).digest != approval.policy_digest:
        raise fulfilment.FulfilmentError('Policy changed. Please request a new preview and confirm again.')
    payload = approval.payload
    if fulfilment.fingerprint(payload) != approval.digest:
        raise fulfilment.FulfilmentError('Preview changed; request a new preview.')
    line_id, quantity = next(iter(payload['quantities'].items()))
    validated_payload(ref.session, int(line_id), quantity, payload['reason'])
    claim = fulfilment.request_return(ref.order_id, approval.request_id, payload['quantities'],
        payload['reason'], request.user)
    approval.status, approval.result, approval.confirmed_at = 'submitted', claim, timezone.now()
    approval.save()
    from .models import CareEvent, CareTask, CareMessage
    CareEvent.objects.create(task=approval.task, kind='return_submitted', data={'return_id': str(claim.pk)})
    CareTask.objects.filter(pk=approval.task_id).update(status='completed', error='')
    CareMessage.objects.create(session=ref.session, role='assistant',
        content=f'Return request {claim.pk} was submitted for store review. Wait for approval and instructions before posting. No refund was made.')
    return claim


@transaction.atomic
def reconcile_previews(session):
    """Allow a new message after expiry/policy replacement; never auto-submit."""
    fulfilment.locked_order(session.order_id)
    try:
        policy_digest = current_policy(session).digest
    except fulfilment.FulfilmentError:
        policy_digest = None
    from .models import CareTask, CareEvent
    for p in CareApproval.objects.select_for_update().filter(session=session, status='pending'):
        if p.expires_at <= timezone.now() or p.policy_digest != policy_digest:
            p.status = 'expired'
            p.save(update_fields=['status'])
            CareTask.objects.filter(pk=p.task_id, status='awaiting_confirmation').update(status='needs_input')
            CareEvent.objects.create(task=p.task, kind='preview_expired',
                data={'next': 'Send a new message to prepare and confirm a current preview.'})


def dispatch(session, task, name, arguments):
    # No arbitrary Python, HTTP, filesystem or model-supplied user/order identifiers.
    if not isinstance(arguments, dict):
        raise ValueError('invalid_arguments')
    session.order.refresh_from_db()
    if session.owner_id and session.order.user_id not in (None, session.owner_id):
        raise PermissionDenied
    if name == 'get_order_summary' and not arguments:
        return summary(session)
    if name == 'get_shipment_status' and not arguments:
        return shipment_status(session)
    if name == 'search_policy' and set(arguments) == {'query'}:
        from .aftercare_knowledge import search
        return search(session, arguments['query'], task=task)
    if name == 'preview_return' and set(arguments) == {'line_id', 'quantity', 'reason'}:
        return preview_return(session, task, **arguments)
    # submit_return deliberately cannot be invoked by the model. Only the
    # CSRF-protected, server-authenticated explicit confirmation endpoint can.
    raise ValueError('unknown_tool_or_arguments')
