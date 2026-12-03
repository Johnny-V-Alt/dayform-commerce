from django.contrib import messages
from django.conf import settings
from django.core import signing
from django.db import transaction
from django.utils import timezone
from datetime import timedelta
from collections import Counter
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.generic import FormView
from oscar.apps.checkout import views as oscar_views
from oscar.apps.checkout.exceptions import FailedPreCondition
from oscar.apps.payment.exceptions import PaymentError
from oscar.core.loading import get_model

from store.checkout_forms import InternationalShippingAddressForm, InternationalUserAddressForm
from store.checkout_pricing import QuoteUnavailable, apply_item_taxes, demo_mode, make_quote
from store.checkout_shipping import Repository


class StoreCheckoutMixin:
    def check_basket_is_valid(self, request):
        super().check_basket_is_valid(request)
        for line in request.basket.all_lines():
            product = line.product
            price = line.purchase_info.price
            if not product.is_public or (product.is_child and not product.parent.is_public) or not price.exists or price.currency != request.basket.currency:
                raise FailedPreCondition(url=reverse("basket:summary"), message="An item is no longer available at a valid price. Please review your basket.")

    def get_shipping_address(self, basket):
        address = super().get_shipping_address(basket)
        if not address:
            return None
        data = {field: str(getattr(address, field, "") or "") for field in InternationalShippingAddressForm.Meta.fields}
        data["country"] = address.country_id
        form = InternationalShippingAddressForm(data)
        return form.instance if form.is_valid() else None

    def build_submission(self, **kwargs):
        address = self.get_shipping_address(self.request.basket)
        applied, error = {}, ""
        if address:
            try:
                applied = apply_item_taxes(self.request.basket, address, self.request)
            except QuoteUnavailable as exc:
                error = str(exc)
        submission = super().build_submission(**kwargs)
        quote = None
        if address and submission.get("shipping_method") and not error:
            try:
                quote = make_quote(submission, applied)
            except QuoteUnavailable as exc:
                error = str(exc)
        if quote:
            submission["order_kwargs"]["checkout_snapshot"] = quote
        submission.update(checkout_quote=quote, quote_error=error, quote_token=signing.dumps(quote["fingerprint"], salt="dayform-checkout") if quote else "", checkout_demo=demo_mode())
        return submission

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["checkout_demo"] = demo_mode()
        return context


class IndexView(StoreCheckoutMixin, oscar_views.IndexView):
    template_name = "store/checkout/gateway.html"


class ShippingAddressView(StoreCheckoutMixin, oscar_views.ShippingAddressView):
    template_name = "store/checkout/address.html"
    form_class = InternationalShippingAddressForm
    # A destination is also needed to calculate tax on non-shipped goods.
    skip_conditions = []

    def get_initial(self):
        initial = super().get_initial() or {}
        if not initial.get("country"):
            initial["country"] = get_model("address", "Country").objects.filter(pk="US", is_shipping_country=True).first()
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # An address draft is not a confirmed quote for the prior address.
        context["checkout_quote"] = None
        context["checkout_step"] = "address"
        return context

    def post(self, request, *args, **kwargs):
        if request.POST.get("refresh_country"):
            initial = {field: request.POST.get(field, "") for field in self.form_class.Meta.fields}
            return self.render_to_response(self.get_context_data(form=self.form_class(initial=initial)))
        if request.user.is_authenticated and "address_id" in request.POST:
            address = get_object_or_404(request.user.addresses, pk=request.POST["address_id"])
            if request.POST.get("action") != "ship_to":
                from django.http import HttpResponseBadRequest
                return HttpResponseBadRequest()
            data = {field: str(getattr(address, field, "") or "") for field in self.form_class.Meta.fields}
            data["country"] = address.country_id
            form = self.form_class(data)
            return self.form_valid(form) if form.is_valid() else self.form_invalid(form)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        self.checkout_session._unset("shipping", "method_code")
        self.checkout_session._unset("shipping", "user_address_id")
        self.checkout_session.bill_to_shipping_address()
        return super().form_valid(form)


class UserAddressUpdateView(StoreCheckoutMixin, oscar_views.UserAddressUpdateView):
    form_class = InternationalUserAddressForm


class ShippingMethodView(StoreCheckoutMixin, oscar_views.ShippingMethodView):
    template_name = "store/checkout/delivery.html"

    def get(self, request, *args, **kwargs):
        if not self.get_shipping_address(request.basket):
            return redirect("checkout:shipping-address")
        if not request.basket.is_shipping_required():
            self.checkout_session.use_shipping_method("no-shipping-required")
            return redirect("checkout:payment-method")
        self._methods = self.get_available_shipping_methods()
        return FormView.get(self, request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        options = []
        for method in self._methods:
            wrapped = getattr(method, "method", method)
            base = wrapped if hasattr(wrapped, "service") else method
            options.append({"method": method, "charge": method.calculate(self.request.basket), "minimum_days": getattr(base, "minimum_days", ""), "maximum_days": getattr(base, "maximum_days", "")})
        context.update(delivery_options=options, checkout_step="delivery", selected_method=self.request.POST.get("method_code", self.checkout_session.shipping_method_code(self.request.basket)))
        return context


class PaymentMethodView(StoreCheckoutMixin, oscar_views.PaymentMethodView):
    pass


class PaymentDetailsView(StoreCheckoutMixin, oscar_views.PaymentDetailsView):
    template_name_preview = "store/checkout/review.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["checkout_step"] = "review"
        from store.paypal_gateway import configuration_error
        context.update(paypal_configuration_error=configuration_error(), paypal_environment=settings.PAYPAL_ENVIRONMENT)
        context["paypal_required"] = getattr(settings, "STOREFRONT_REQUIRE_PAYPAL", False)
        return context

    def get_pre_conditions(self, request):
        return super().get_pre_conditions(request) + ["check_quote_is_ready"]

    def check_quote_is_ready(self, request):
        submission = self.build_submission()
        if not submission["checkout_quote"]:
            raise FailedPreCondition(url=reverse("checkout:shipping-method"), message=submission["quote_error"] or "Choose an available delivery method to obtain a complete quote.")

    def get(self, request, *args, **kwargs):
        if not self.preview:
            return redirect("checkout:preview")
        return super().get(request, *args, **kwargs)

    def handle_place_order_submission(self, request):
        submission = self.build_submission()
        quote = submission.pop("checkout_quote")
        submission.pop("quote_error")
        submission.pop("quote_token")
        submission.pop("checkout_demo")
        try:
            fingerprint = signing.loads(request.POST.get("quote_token", ""), salt="dayform-checkout", max_age=1800)
            if not quote or fingerprint != quote["fingerprint"]:
                raise signing.BadSignature()
        except signing.BadSignature:
            messages.warning(request, "Your order or quote changed, or the confirmation expired. Please review the updated amounts and confirm again.")
            return self.render_preview(request)
        if request.POST.get("payment_method") == "paypal":
            return self.place_pending_paypal_order(submission)
        if getattr(settings, "STOREFRONT_REQUIRE_PAYPAL", False):
            messages.error(request, "This integration environment requires PayPal sandbox payment. No order was placed.")
            return self.render_preview(request)
        if not demo_mode():
            messages.error(request, "Live payment is not connected. This store cannot accept a live order yet.")
            return self.render_preview(request)
        return self.submit(**submission)

    def place_pending_paypal_order(self, submission):
        from store.models import PayPalPayment
        from store.paypal_gateway import GatewayError, configuration_error, validate_amount
        error = configuration_error()
        if error:
            messages.error(self.request, error)
            return self.render_preview(self.request)
        try:
            validate_amount(submission["order_total"].incl_tax, submission["order_total"].currency)
        except GatewayError as exc:
            messages.error(self.request, str(exc))
            return self.render_preview(self.request)
        basket = submission["basket"]
        with transaction.atomic():
            Basket = get_model("basket", "Basket")
            locked = Basket.objects.select_for_update().get(pk=basket.pk)
            if locked.status != Basket.OPEN:
                existing = PayPalPayment.objects.filter(order__basket_id=basket.pk).first()
                return redirect("paypal-payment", pk=existing.pk) if existing else redirect("basket:summary")
            records = {record.pk: record for record in get_model("partner", "StockRecord").objects.select_for_update().filter(pk__in=[line.stockrecord_id for line in basket.all_lines()]).order_by("pk")}
            quantities = Counter()
            for line in basket.all_lines():
                quantities[line.stockrecord_id] += line.quantity
            for line in basket.all_lines():
                record = records[line.stockrecord_id]
                if record.price != line.stockrecord.price or record.price_currency != line.stockrecord.price_currency or (record.can_track_allocations and record.net_stock_level < quantities[record.pk]):
                    messages.warning(self.request, "Price or availability changed. Review your basket before paying.")
                    return redirect("basket:summary")
            self._placing_paypal = True
            kwargs = submission.pop("order_kwargs")
            kwargs["status"] = "Awaiting payment"
            submission.pop("payment_kwargs", None)
            return self.handle_order_placement(order_number=self.generate_order_number(basket), **submission, **kwargs)

    def handle_successful_order(self, order):
        if not getattr(self, "_placing_paypal", False):
            return super().handle_successful_order(order)
        from store.models import PayPalPayment
        payment = PayPalPayment.objects.create(order=order, environment=settings.PAYPAL_ENVIRONMENT, expires_at=timezone.now() + timedelta(minutes=settings.PAYPAL_ORDER_LIFETIME_MINUTES))
        from store.notifications import enqueue
        enqueue(order, "ORDER_PLACED", f"order:{order.pk}:placed")
        self.checkout_session.flush()
        self.request.session["checkout_order_id"] = order.pk
        return redirect("paypal-payment", pk=payment.pk)

    def handle_payment(self, order_number, total, **kwargs):
        if not demo_mode():
            raise PaymentError("Live payment is not connected.")
        return super().handle_payment(order_number, total, **kwargs)


class ThankYouView(oscar_views.ThankYouView):
    template_name = "store/checkout/thank_you.html"

    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        order = response.context_data.get("order")
        payment = getattr(order, "paypal_payment", None)
        return redirect("paypal-payment", pk=payment.pk) if payment else response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        order = context.get("order")
        record = getattr(order, "checkout_record", None)
        context.update(checkout_quote=record.snapshot if record else None, checkout_demo=record.snapshot["mode"] == "demo" if record else demo_mode(), checkout_step="complete")
        return context
