import json
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import permission_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.http import HttpResponseBadRequest, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from post_office.models import STATUS

from store.fulfilment_views import private
from store.models import OrderNotification


@staff_member_required(login_url="dashboard:login")
@permission_required("store.view_ordernotification", raise_exception=True)
def dashboard(request):
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])
    notices = OrderNotification.objects.select_related("order", "email")
    if request.GET.get("q"):
        notices = notices.filter(order__number=request.GET["q"])
    try:
        health = json.loads((Path(settings.DATA_DIR) / "email-worker-state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        health = {}
    checked_at = parse_datetime(health.get("checked_at", ""))
    worker_recent = bool(checked_at and timezone.is_aware(checked_at) and (timezone.now() - checked_at).total_seconds() < 30)
    health["checked_at"] = checked_at
    return private(render(request, "store/notifications/dashboard.html", {"page": Paginator(notices, 30).get_page(request.GET.get("page")), "health": health, "worker_recent": worker_recent, "mode": settings.STOREFRONT_EMAIL_MODE}))


@staff_member_required(login_url="dashboard:login")
@permission_required("store.view_ordernotification", raise_exception=True)
def detail(request, pk):
    notice = get_object_or_404(OrderNotification.objects.select_related("order", "email"), pk=pk)
    if request.method == "POST":
        if not request.user.has_perm("store.retry_ordernotification"):
            raise PermissionDenied
        if request.POST.get("action") != "retry":
            return HttpResponseBadRequest()
        with transaction.atomic():
            notice = OrderNotification.objects.select_for_update().get(pk=pk)
            if notice.state == "error":
                notice.state, notice.attempts, notice.next_attempt_at, notice.last_error = "pending", 0, None, ""
                notice.save()
                messages.success(request, "Rendering retry queued. The worker will process it.")
            elif notice.email_id:
                email = notice.email.__class__.objects.select_for_update().get(pk=notice.email_id)
                if email.status == STATUS.failed:
                    email.status, email.number_of_retries, email.scheduled_time = STATUS.requeued, 0, None
                    email.save(update_fields=["status", "number_of_retries", "scheduled_time"])
                    messages.success(request, "Failed delivery queued for retry using the same message record and ID.")
                else:
                    messages.info(request, "This message is already queued or accepted. No duplicate was created.")
        return redirect("email-detail", pk=pk)
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET", "POST"])
    return private(render(request, "store/notifications/detail.html", {"notice": notice, "logs": notice.email.logs.order_by("-date") if notice.email_id else []}))
