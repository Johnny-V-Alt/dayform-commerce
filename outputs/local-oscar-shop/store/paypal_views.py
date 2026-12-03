import json
import uuid
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import permission_required
from django.db import transaction
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from store.models import PayPalPayment, PayPalRefund
from store.paypal_gateway import GatewayError, PayPalGateway, configuration_error
from store import paypal_service as service


def private_response(response):
    response["Referrer-Policy"] = "no-referrer"
    response["Cache-Control"] = "private, no-store"
    return response


@transaction.non_atomic_requests
@never_cache
def payment_detail(request, pk):
    payment = get_object_or_404(PayPalPayment.objects.select_related("order"), pk=pk)
    if request.method == "POST":
        try:
            action = request.POST.get("action")
            if action == "start":
                payment = service.initiate(pk)
                if payment.status == "approval_required":
                    return private_response(redirect(payment.approval_url))
            elif action == "capture":
                service.capture(pk)
            elif action == "refresh":
                service.reconcile(pk)
            elif action == "cancel":
                service.close_unpaid(pk)
            else:
                return HttpResponseBadRequest()
        except GatewayError as exc:
            messages.error(request, str(exc))
        return private_response(redirect("paypal-payment", pk=pk))
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET", "POST"])
    return private_response(render(request, "store/checkout/paypal.html", {
        "payment": payment, "checkout_quote": payment.order.checkout_record.snapshot,
        "basket": request.basket,
        "checkout_demo": payment.environment == "sandbox", "checkout_step": "review",
        "paypal_configuration_error": configuration_error(),
        "refunded_amount": sum((source.amount_refunded for source in payment.order.sources.all()), Decimal("0")),
        "checkout_order_saved": True,
    }))


@require_GET
def payment_return(request, pk):
    payment = get_object_or_404(PayPalPayment, pk=pk)
    if not payment.provider_order_id or request.GET.get("token") != payment.provider_order_id:
        return HttpResponseBadRequest("The PayPal return does not match this payment.")
    # GET never captures or cancels money. A signed webhook or CSRF-protected
    # confirmation POST performs capture, independent of browser query claims.
    messages.info(request, "Returned from PayPal. Confirm or check payment below; this return link alone does not prove payment.")
    return private_response(redirect("paypal-payment", pk=pk))


@require_GET
def payment_cancel(request, pk):
    get_object_or_404(PayPalPayment, pk=pk)
    messages.info(request, "You returned without completing PayPal approval. You may retry or cancel the unpaid order below.")
    return private_response(redirect("paypal-payment", pk=pk))


@transaction.non_atomic_requests
@csrf_exempt
@require_POST
def webhook(request):
    if len(request.body) > 262144:
        return HttpResponseBadRequest()
    try:
        event = json.loads(request.body)
        if not isinstance(event, dict):
            return HttpResponseBadRequest()
    except (ValueError, UnicodeDecodeError):
        return HttpResponseBadRequest()
    try:
        if not PayPalGateway().verify_webhook(request.headers, event):
            return HttpResponse("Invalid PayPal signature", status=400)
        service.handle_webhook(event)
    except GatewayError:
        # PayPal retries failed delivery. Do not acknowledge unprocessed events.
        return HttpResponse("Notification could not be confirmed; retry later.", status=503)
    return HttpResponse("OK")


class RefundForm(forms.Form):
    request_id = forms.UUIDField(widget=forms.HiddenInput)
    amount = forms.DecimalField(min_value=Decimal("0.01"), max_digits=12, decimal_places=2)
    reason = forms.CharField(max_length=200, required=False)


@staff_member_required(login_url="dashboard:login")
@permission_required("store.view_paypalpayment", raise_exception=True)
@require_GET
def dashboard(request):
    return render(request, "store/checkout/paypal_dashboard.html", {
        "payments": PayPalPayment.objects.select_related("order").order_by("-created_at")[:100],
        "paypal_configuration_error": configuration_error(),
    })


@transaction.non_atomic_requests
@staff_member_required(login_url="dashboard:login")
@permission_required("store.view_paypalpayment", raise_exception=True)
def dashboard_detail(request, pk):
    payment = get_object_or_404(PayPalPayment.objects.select_related("order"), pk=pk)
    form = RefundForm(initial={"request_id": uuid.uuid4()})
    if request.method == "POST":
        from django.core.exceptions import PermissionDenied
        action = request.POST.get("action")
        if not request.user.has_perm("store.refund_paypalpayment" if action in {"refund", "retry-refund"} else "store.change_paypalpayment"):
            raise PermissionDenied
        try:
            if action == "refund":
                form = RefundForm(request.POST)
                if form.is_valid():
                    service.request_refund(pk, user=request.user, **form.cleaned_data)
                    messages.info(request, "Refund request checked. See its recorded status below.")
                    return redirect("paypal-dashboard-detail", pk=pk)
            elif action == "retry-refund":
                try:
                    refund_id = uuid.UUID(request.POST.get("refund_id", ""))
                except (ValueError, TypeError, AttributeError):
                    return HttpResponseBadRequest()
                refund = get_object_or_404(payment.refunds, pk=refund_id)
                if refund.provider_refund_id:
                    service.apply_refund_result(refund.pk, PayPalGateway(payment.environment).get_refund(refund.provider_refund_id))
                else:
                    service.request_refund(pk, refund.pk, refund.amount, refund.reason, request.user)
                return redirect("paypal-dashboard-detail", pk=pk)
            elif action == "refresh":
                service.reconcile(pk)
                return redirect("paypal-dashboard-detail", pk=pk)
            elif action == "cancel":
                service.close_unpaid(pk)
                return redirect("paypal-dashboard-detail", pk=pk)
            else:
                return HttpResponseBadRequest()
        except GatewayError as exc:
            messages.error(request, str(exc))
        payment.refresh_from_db()
    elif request.method != "GET":
        return HttpResponseNotAllowed(["GET", "POST"])
    source = payment.order.sources.filter(reference=payment.capture_id).first()
    return render(request, "store/checkout/paypal_dashboard_detail.html", {
        "payment": payment, "form": form, "refunds": payment.refunds.order_by("-created_at"),
        "source": source, "paypal_configuration_error": configuration_error(),
    })
