import uuid
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import permission_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404, HttpResponseBadRequest, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.crypto import constant_time_compare
from django.views.decorators.cache import never_cache
from oscar.core.loading import get_model

from store import fulfilment_service as service
from store.fulfilment_forms import DispatchForm, ReturnForm, ReceiveForm, TrackingForm, DecisionForm
from store.models import FulfilmentShipment, ReturnRequest
from store.paypal_gateway import GatewayError
from store.paypal_views import RefundForm


def require_permission(request, name):
    if not request.user.has_perm("store." + name):
        raise PermissionDenied


def private(response):
    response["Cache-Control"] = "private, no-store"
    response["Referrer-Policy"] = "no-referrer"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


@staff_member_required(login_url="dashboard:login")
@permission_required("store.view_fulfilmentshipment", raise_exception=True)
def dashboard(request):
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])
    orders = get_model("order", "Order").objects.order_by("-date_placed")
    return render(request, "store/fulfilment/dashboard.html", {
        "page": Paginator(orders, 25).get_page(request.GET.get("page")),
        "returns": ReturnRequest.objects.select_related("order").order_by("-created_at")[:50] if request.user.has_perm("store.view_returnrequest") else [],
    })


@staff_member_required(login_url="dashboard:login")
@permission_required("store.view_fulfilmentshipment", raise_exception=True)
def order_detail(request, number):
    order = get_object_or_404(get_model("order", "Order"), number=number)
    rows = service.line_overview(order)
    form = DispatchForm(rows=rows)
    if request.method == "POST":
        require_permission(request, "dispatch_fulfilmentshipment")
        form = DispatchForm(request.POST, rows=rows)
        if form.is_valid():
            try:
                service.dispatch(order.pk, form.cleaned_data["request_id"], form.quantities(), form.cleaned_data["carrier"], form.cleaned_data["tracking_number"], request.user, form.cleaned_data["easypost_tracker_id"])
                messages.success(request, "Parcel saved. The selected stock allocations were consumed once.")
                return redirect("fulfilment-order", number=number)
            except service.FulfilmentError as exc:
                form.add_error(None, str(exc))
    elif request.method != "GET":
        return HttpResponseNotAllowed(["GET", "POST"])
    return render(request, "store/fulfilment/order.html", {"order": order, "rows": rows, "form": form, "demo_order": service.demo_order(order), "shipments": order.fulfilment_shipments.prefetch_related("event__line_quantities__line"), "returns": order.return_requests.all()})


@transaction.non_atomic_requests
@staff_member_required(login_url="dashboard:login")
@permission_required("store.view_fulfilmentshipment", raise_exception=True)
def shipment_detail(request, pk):
    parcel = get_object_or_404(FulfilmentShipment.objects.select_related("order", "event"), pk=pk)
    form = TrackingForm()
    if request.method == "POST":
        require_permission(request, "change_fulfilmentshipment")
        try:
            if request.POST.get("action") == "sync":
                from store.fulfilment_tracking import sync_tracking
                sync_tracking(pk, request.user)
                messages.success(request, "Provider tracking checked.")
                return redirect("fulfilment-shipment", pk=pk)
            if request.POST.get("action") != "update":
                return HttpResponseBadRequest()
            form = TrackingForm(request.POST)
            if form.is_valid():
                service.update_shipment(pk, user=request.user, **form.cleaned_data)
                messages.success(request, "Tracking update recorded.")
                return redirect("fulfilment-shipment", pk=pk)
        except service.FulfilmentError as exc:
            form.add_error(None, str(exc))
    elif request.method != "GET":
        return HttpResponseNotAllowed(["GET", "POST"])
    return render(request, "store/fulfilment/shipment.html", {"parcel": parcel, "form": form, "updates": parcel.updates.all(), "demo_order": service.demo_order(parcel.order)})


@staff_member_required(login_url="dashboard:login")
@permission_required("store.view_fulfilmentshipment", raise_exception=True)
def packing_slip(request, pk):
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])
    parcel = get_object_or_404(FulfilmentShipment.objects.select_related("order__shipping_address", "event"), pk=pk)
    return private(render(request, "store/fulfilment/packing_slip.html", {"parcel": parcel, "demo_order": service.demo_order(parcel.order)}))


@transaction.non_atomic_requests
@staff_member_required(login_url="dashboard:login")
@permission_required("store.view_returnrequest", raise_exception=True)
def return_detail(request, pk):
    claim = get_object_or_404(ReturnRequest.objects.select_related("order"), pk=pk)
    rows = service.received_rows(claim)
    receive_form, refund_form, decision_form = ReceiveForm(rows=rows), RefundForm(initial={"request_id": uuid.uuid4()}), DecisionForm()
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "receive":
                require_permission(request, "receive_returnrequest")
                receive_form = ReceiveForm(request.POST, rows=rows)
                if receive_form.is_valid():
                    service.receive_return(pk, receive_form.cleaned_data["request_id"], receive_form.quantities("qty"), receive_form.quantities("restock"), receive_form.cleaned_data["note"], request.user)
                    return redirect("fulfilment-return", pk=pk)
            elif action == "refund":
                require_permission(request, "refund_paypalpayment")
                refund_form = RefundForm(request.POST)
                if refund_form.is_valid():
                    from store.paypal_service import request_refund
                    payment = getattr(claim.order, "paypal_payment", None)
                    if not payment:
                        raise service.FulfilmentError("This local demonstration order has no PayPal capture to refund.")
                    request_refund(payment.pk, user=request.user, return_request_id=claim.pk, **refund_form.cleaned_data)
                    messages.info(request, "Refund request recorded. Its confirmed status is shown separately from goods receipt.")
                    return redirect("fulfilment-return", pk=pk)
            elif action in {"approve", "reject", "close", "tracking"}:
                require_permission(request, "approve_returnrequest")
                decision_form = DecisionForm(request.POST)
                if decision_form.is_valid():
                    if action == "approve" and not decision_form.cleaned_data["note"].strip():
                        raise service.FulfilmentError("Provide return instructions when approving a return.")
                    service.decide_return(pk, action, user=request.user, **decision_form.cleaned_data)
                    return redirect("fulfilment-return", pk=pk)
            else:
                return HttpResponseBadRequest()
        except (service.FulfilmentError, GatewayError) as exc:
            messages.error(request, str(exc))
        claim.refresh_from_db()
        rows = service.received_rows(claim)
    elif request.method != "GET":
        return HttpResponseNotAllowed(["GET", "POST"])
    return render(request, "store/fulfilment/return.html", {"claim": claim, "rows": rows, "receive_form": receive_form, "refund_form": refund_form, "decision_form": decision_form, "credit": service.return_credit(claim), "refunds": claim.refunds.all(), "receipts": claim.receipts.prefetch_related("lines__line"), "demo_order": service.demo_order(claim.order)})


@never_cache
def customer_order(request, number, hash=None):
    order = get_object_or_404(get_model("order", "Order"), number=number)
    owner = request.user.is_authenticated and order.user_id == request.user.pk
    if not owner and (not hash or not constant_time_compare(hash, order.verification_hash())):
        raise Http404
    rows = service.line_overview(order)
    form = ReturnForm(rows=rows, mode="return")
    if request.method == "POST":
        try:
            action = request.POST.get("action")
            if action == "request_return":
                form = ReturnForm(request.POST, rows=rows, mode="return")
                if form.is_valid():
                    service.request_return(order.pk, form.cleaned_data["request_id"], form.quantities(), form.cleaned_data["reason"], request.user)
                    messages.success(request, "Return request saved. Wait for approval and return instructions before posting items.")
                    return redirect(request.path)
            elif action in {"cancel", "tracking"}:
                import uuid
                try:
                    claim_id = uuid.UUID(request.POST.get("return_id", ""))
                except (ValueError, TypeError, AttributeError):
                    return HttpResponseBadRequest()
                claim = get_object_or_404(order.return_requests, pk=claim_id)
                decision = DecisionForm(request.POST)
                if decision.is_valid():
                    service.decide_return(claim.pk, action, user=request.user, **decision.cleaned_data)
                    return redirect(request.path)
                form.add_error(None, "Check the return tracking number.")
            else:
                return HttpResponseBadRequest()
        except service.FulfilmentError as exc:
            form.add_error(None, str(exc))
    elif request.method != "GET":
        return HttpResponseNotAllowed(["GET", "POST"])
    claims = [{"claim": claim, "rows": service.received_rows(claim), "refunds": claim.refunds.all()} for claim in order.return_requests.order_by("-created_at")]
    care_url = reverse('care-start', kwargs={'number': number}) if owner else reverse('care-guest', kwargs={'number': number, 'verification': hash})
    return private(render(request, "store/fulfilment/customer.html", {"order": order, "rows": rows, "form": form, "claims": claims, "shipments": order.fulfilment_shipments.prefetch_related("updates", "event__line_quantities__line"), "demo_order": service.demo_order(order), "care_url": care_url}))
