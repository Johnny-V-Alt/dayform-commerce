"""Transactional outbox; native Oscar renders and Post Office delivers mail."""
from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import F, Q
from django.urls import reverse
from django.utils import timezone, translation
from oscar.apps.order.utils import OrderDispatcher as OscarOrderDispatcher
from oscar.core.loading import get_model

from store.email_backend import QueuedEmailBackend
from store.models import OrderNotification

TITLES = {
    "ORDER_PLACED": "Order confirmation", "PAYMENT_RECEIVED": "Payment received",
    "ORDER_DISPATCHED": "Your parcel has been dispatched", "RETURN_REQUESTED": "Return request received",
    "RETURN_APPROVED": "Return approved", "RETURN_REJECTED": "Return request declined",
    "RETURN_RECEIVED": "Returned items inspected", "REFUND_COMPLETED": "Refund confirmed",
}


def enqueue(order, code, event_key, **details):
    from store.fulfilment_service import demo_order
    is_demo = demo_order(order)
    recipient = order.user.email if order.user_id else order.guest_email
    valid = True
    try:
        validate_email(recipient or "")
    except ValidationError:
        valid = False
    payload = {
        "title": TITLES[code], "number": order.number, "total": str(order.total_incl_tax),
        "currency": order.currency, "order_status": order.status, "demo": is_demo,
        "items": [{"title": line.title, "sku": line.partner_sku, "quantity": line.quantity} for line in order.lines.all()],
        **details,
    }
    notification, _ = OrderNotification.objects.get_or_create(event_key=event_key, defaults={
        "order": order, "code": code, "recipient": recipient or "", "payload": payload,
        "delivery_mode": "local" if is_demo else settings.STOREFRONT_EMAIL_MODE,
        "state": "pending" if valid else "skipped", "last_error": "" if valid else "No valid customer email address.",
    })
    if notification.order_id != order.pk or notification.code != code:
        raise ValueError("A notification key was reused for a different business event.")
    return notification


def context_for(notification):
    origin = settings.STOREFRONT_EMAIL_BASE_URL
    parsed = urlsplit(origin)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in {"", "/"}:
        raise ValueError("Configure a valid store email origin.")
    if notification.delivery_mode == "smtp" and parsed.scheme != "https":
        raise ValueError("External notification links require an HTTPS store origin.")
    order = notification.order
    path = reverse("guest-fulfilment", kwargs={"number": order.number, "hash": order.verification_hash()})
    return {"order": order, "notice": notification.payload,
            "notice_subject": ("[LOCAL TEST] " if notification.payload["demo"] else "") + notification.payload["title"] + " — " + order.number,
            "order_url": origin + path, "brand": settings.STOREFRONT_BRAND}


def render_one(pk):
    with transaction.atomic():
        # Reserve SQLite's writer before reading; SELECT FOR UPDATE additionally
        # locks the row on PostgreSQL. Email + event + job update commit together.
        OrderNotification.objects.filter(pk=pk).update(attempts=F("attempts"))
        notice = OrderNotification.objects.select_for_update(of=("self",)).select_related("order__user").get(pk=pk)
        if notice.state not in {"pending", "error"} or notice.email_id or notice.attempts >= 5:
            return False
        notice.attempts += 1
        try:
            with transaction.atomic(), translation.override("en-gb"):
                event_type, _ = get_model("communication", "CommunicationEventType").objects.get_or_create(code=notice.code, defaults={
                    "name": TITLES[notice.code],
                    **({} if notice.code == "ORDER_PLACED" else {
                        "email_subject_template": "{{ notice_subject }}",
                        "email_body_template": '{% include "store/emails/event.txt" %}',
                        "email_body_html_template": '{% include "store/emails/event.html" %}',
                    }),
                })
                connection = QueuedEmailBackend(mode=notice.delivery_mode, notification_id=notice.pk)
                dispatcher = OscarOrderDispatcher(mail_connection=connection)
                context = context_for(notice)
                # Use Oscar's original template resolution and anonymous/user
                # dispatch paths. Pin the captured recipient via its native API.
                messages = dispatcher.dispatcher.get_messages(notice.code, context)
                if not messages["subject"] or not (messages["body"] or messages["html"]):
                    raise ValueError("The communication template rendered an empty message.")
                if notice.order.is_anonymous:
                    dispatcher.dispatch_order_messages(notice.order, messages, notice.code, email_address=notice.recipient)
                else:
                    # Account email changes after enqueue must not redirect an
                    # existing private order notification to a new recipient.
                    dispatched = dispatcher.dispatcher.dispatch_anonymous_messages(notice.recipient, messages)
                    dispatcher.create_communication_event(notice.order, event_type, dispatched)
                notice.email = connection.emails[0]
                notice.state, notice.last_error = "queued", ""
                notice.queued_at, notice.next_attempt_at = timezone.now(), None
                notice.save()
            return True
        except Exception as exc:
            notice.email = None
            notice.queued_at = None
            notice.state = "error"
            notice.last_error = f"{type(exc).__name__}: {exc}"[:250]
            notice.next_attempt_at = timezone.now() + timedelta(seconds=15)
            notice.save()
            return False


def queue_pending(limit=25):
    pending = OrderNotification.objects.filter(state__in=["pending", "error"], attempts__lt=5).filter(Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=timezone.now()))
    return sum(render_one(pk) for pk in list(pending.order_by("created_at").values_list("pk", flat=True)[:limit]))
