from decimal import Decimal
import uuid

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from .aftercare_models import CareSession, CareMessage, CareTask, CareEvent, CareCall, CareApproval, CareDocument  # noqa: F401


class ProductAgentRun(models.Model):
    """Durable, staff-owned three-stage draft; no automatic publishing."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request_key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    product = models.ForeignKey("catalogue.Product", on_delete=models.PROTECT)
    owner = models.ForeignKey("auth.User", on_delete=models.PROTECT)
    status = models.CharField(max_length=16, default="queued", choices=[(s, s) for s in ("queued", "running", "review", "failed", "applied")])
    snapshot = models.JSONField(default=dict)
    steps = models.JSONField(default=dict)
    calls = models.JSONField(default=list)
    draft = models.JSONField(default=dict)
    review = models.JSONField(default=dict)
    budget_usd = models.DecimalField(max_digits=9, decimal_places=6, default=0.1)
    attempts = models.PositiveIntegerField(default=0)
    error_code = models.CharField(max_length=64, blank=True)
    lease = models.UUIDField(null=True, blank=True)
    lease_until = models.DateTimeField(null=True, blank=True)
    revision = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"], name="agent_queue_idx")]


class OrderNotification(models.Model):
    """Durable business event, linked to the unmodified Post Office queue."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_key = models.CharField(max_length=180, unique=True)
    code = models.CharField(max_length=64)
    order = models.ForeignKey("order.Order", on_delete=models.PROTECT, related_name="email_notifications")
    recipient = models.EmailField(blank=True)
    payload = models.JSONField(default=dict)
    delivery_mode = models.CharField(max_length=10, choices=[("local", "Local capture"), ("smtp", "External SMTP")])
    email = models.OneToOneField("post_office.Email", null=True, blank=True, on_delete=models.SET_NULL, related_name="order_notification")
    state = models.CharField(max_length=20, default="pending", choices=[("pending", "Pending rendering"), ("queued", "Queued"), ("error", "Rendering error"), ("skipped", "No valid recipient")])
    attempts = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=250, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    queued_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        permissions = [("retry_ordernotification", "Can retry failed order notifications")]

    @property
    def delivery_status(self):
        from post_office.models import STATUS
        if self.state != "queued":
            return self.get_state_display()
        if not self.email_id:
            return "Archived queue record"
        if self.email.status == STATUS.sent:
            return "Captured locally" if self.delivery_mode == "local" else "Accepted by SMTP"
        return self.email.get_status_display()


class DeliveryService(models.Model):
    """Store settings around Oscar's existing charge/weight models."""
    charges = models.OneToOneField("shipping.OrderAndItemCharges", null=True, blank=True, on_delete=models.PROTECT)
    weight_method = models.OneToOneField("shipping.WeightBased", null=True, blank=True, on_delete=models.PROTECT)
    currency = models.CharField(max_length=3, default="CNY")
    active = models.BooleanField(default=True)
    is_demo = models.BooleanField(default=True)
    minimum_days = models.PositiveSmallIntegerField(default=5)
    maximum_days = models.PositiveSmallIntegerField(default=10)
    excluded_regions = models.JSONField(default=list, blank=True, help_text='Region codes such as ["US-HI", "US-AK"].')
    priority = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["priority", "id"]
        constraints = [models.CheckConstraint(condition=(models.Q(charges__isnull=False, weight_method__isnull=True) | models.Q(charges__isnull=True, weight_method__isnull=False)), name="one_delivery_pricing_method")]

    @property
    def method(self):
        return self.charges if self.charges_id else self.weight_method

    def __str__(self):
        return str(self.method)

    def clean(self):
        if bool(self.charges_id) == bool(self.weight_method_id):
            raise ValidationError("Choose exactly one Oscar pricing method.")
        if self.minimum_days > self.maximum_days:
            raise ValidationError("Minimum delivery days cannot exceed maximum days.")
        if not isinstance(self.excluded_regions, list) or any(not isinstance(code, str) or len(code) > 12 for code in self.excluded_regions):
            raise ValidationError("Excluded regions must be a list of country-region codes.")
        if self.currency != self.currency.upper() or len(self.currency) != 3 or not self.currency.isalpha():
            raise ValidationError("Use a three-letter uppercase currency code.")


class TaxRule(models.Model):
    name = models.CharField(max_length=120)
    country = models.ForeignKey("address.Country", on_delete=models.PROTECT)
    region = models.CharField(max_length=80, blank=True, help_text="Canonical state/province code. Blank is the country fallback.")
    category = models.CharField(max_length=40, default="standard", help_text="Use shipping for delivery tax; product tax_category defaults to standard.")
    currency = models.CharField(max_length=3, default="CNY")
    rate = models.DecimalField(max_digits=7, decimal_places=4, validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))])
    active = models.BooleanField(default=True)
    is_demo = models.BooleanField(default=True)

    class Meta:
        ordering = ["country_id", "region", "category"]
        constraints = [models.UniqueConstraint(fields=["country", "region", "category", "currency", "is_demo"], name="unique_checkout_tax_rule")]

    def __str__(self):
        return self.name

    def clean(self):
        self.region = self.region.strip().upper()
        self.category = self.category.strip().lower()
        self.currency = self.currency.strip().upper()


class CheckoutRecord(models.Model):
    """Immutable calculation snapshot alongside Oscar's captured order prices."""
    order = models.OneToOneField("order.Order", on_delete=models.PROTECT, related_name="checkout_record")
    snapshot = models.JSONField()
    fingerprint = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)


class PayPalPayment(models.Model):
    """Durable payment intent; Oscar remains the order/stock/ledger owner."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.OneToOneField("order.Order", on_delete=models.PROTECT, related_name="paypal_payment")
    environment = models.CharField(max_length=10, default="sandbox")
    status = models.CharField(max_length=24, default="created", db_index=True)
    provider_order_id = models.CharField(max_length=64, null=True, blank=True, unique=True)
    capture_id = models.CharField(max_length=64, null=True, blank=True, unique=True)
    approval_url = models.URLField(max_length=1000, blank=True)
    create_request_id = models.UUIDField(default=uuid.uuid4, editable=False)
    capture_request_id = models.UUIDField(default=uuid.uuid4, editable=False)
    operation_started_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()
    last_error = models.CharField(max_length=250, blank=True)
    stock_released = models.BooleanField(default=False)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        permissions = [("refund_paypalpayment", "Can refund a PayPal payment")]

    @property
    def status_label(self):
        return {"created": "Ready to start", "creating": "Connecting to PayPal", "approval_required": "Awaiting PayPal approval", "capturing": "Confirming payment", "pending": "PayPal review pending", "paid": "Paid", "partially_refunded": "Partially refunded", "refunded": "Refunded", "cancelled": "Cancelled", "expired": "Expired", "failed": "Declined", "review": "Store review required"}.get(self.status, "Store review required")


class PayPalRefund(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    payment = models.ForeignKey(PayPalPayment, on_delete=models.PROTECT, related_name="refunds")
    return_request = models.ForeignKey("ReturnRequest", null=True, blank=True, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=24, default="requested")
    provider_refund_id = models.CharField(max_length=64, null=True, blank=True, unique=True)
    reason = models.CharField(max_length=200, blank=True)
    requested_by = models.ForeignKey("auth.User", null=True, on_delete=models.SET_NULL)
    last_error = models.CharField(max_length=250, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class PayPalWebhook(models.Model):
    event_id = models.CharField(primary_key=True, max_length=100)
    event_type = models.CharField(max_length=100)
    resource_id = models.CharField(max_length=100, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    outcome = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class FulfilmentShipment(models.Model):
    """Parcel metadata around Oscar's original ShippingEvent and quantities."""
    CARRIERS = [("ups", "UPS"), ("fedex", "FedEx"), ("dhl", "DHL"), ("usps", "USPS"), ("royalmail", "Royal Mail"), ("other", "Other / manual")]
    STATUSES = [("dispatched", "Dispatched"), ("in_transit", "In transit"), ("out_for_delivery", "Out for delivery"), ("delivered", "Delivered"), ("exception", "Delivery exception"), ("returned", "Returned to sender")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey("order.Order", on_delete=models.PROTECT, related_name="fulfilment_shipments")
    event = models.OneToOneField("order.ShippingEvent", on_delete=models.PROTECT, related_name="parcel")
    carrier = models.CharField(max_length=20, choices=CARRIERS)
    tracking_number = models.CharField(max_length=100)
    status = models.CharField(max_length=24, choices=STATUSES, default="dispatched")
    fingerprint = models.CharField(max_length=64)
    easypost_tracker_id = models.CharField(max_length=64, blank=True)
    provider_updated_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey("auth.User", null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        permissions = [("dispatch_fulfilmentshipment", "Can dispatch order items")]
        constraints = [models.UniqueConstraint(fields=["order", "carrier", "tracking_number"], name="unique_order_parcel_tracking")]

    @property
    def tracking_url(self):
        from store.fulfilment_tracking import carrier_url
        return carrier_url(self.carrier, self.tracking_number)


class ShipmentUpdate(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    shipment = models.ForeignKey(FulfilmentShipment, on_delete=models.PROTECT, related_name="updates")
    status = models.CharField(max_length=24, choices=FulfilmentShipment.STATUSES)
    note = models.CharField(max_length=500, blank=True)
    source = models.CharField(max_length=16, default="manual")
    created_by = models.ForeignKey("auth.User", null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]


class ReturnRequest(models.Model):
    """RMA workflow inspired by OCA/rma; uses Oscar order lines and events."""
    STATUSES = [("requested", "Requested"), ("approved", "Approved"), ("partially_received", "Partially received"), ("received", "Received / inspected"), ("rejected", "Rejected"), ("cancelled", "Cancelled"), ("closed", "Closed")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey("order.Order", on_delete=models.PROTECT, related_name="return_requests")
    status = models.CharField(max_length=24, choices=STATUSES, default="requested")
    reason = models.CharField(max_length=500)
    fingerprint = models.CharField(max_length=64)
    decision_note = models.CharField(max_length=500, blank=True)
    return_tracking_number = models.CharField(max_length=100, blank=True)
    created_by = models.ForeignKey("auth.User", null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        permissions = [("approve_returnrequest", "Can approve or reject returns"), ("receive_returnrequest", "Can receive and inspect returned goods")]


class ReturnLine(models.Model):
    request = models.ForeignKey(ReturnRequest, on_delete=models.PROTECT, related_name="lines")
    line = models.ForeignKey("order.Line", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])

    class Meta:
        constraints = [models.UniqueConstraint(fields=["request", "line"], name="unique_rma_order_line")]


class ReturnReceipt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request = models.ForeignKey(ReturnRequest, on_delete=models.PROTECT, related_name="receipts")
    event = models.OneToOneField("order.ShippingEvent", on_delete=models.PROTECT)
    fingerprint = models.CharField(max_length=64)
    note = models.CharField(max_length=500, blank=True)
    created_by = models.ForeignKey("auth.User", null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)


class ReturnReceiptLine(models.Model):
    receipt = models.ForeignKey(ReturnReceipt, on_delete=models.PROTECT, related_name="lines")
    line = models.ForeignKey("order.Line", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    restock_quantity = models.PositiveIntegerField(default=0)
    refund_limit = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["receipt", "line"], name="unique_return_receipt_line"), models.CheckConstraint(condition=models.Q(restock_quantity__lte=models.F("quantity")), name="restock_not_above_received")]
