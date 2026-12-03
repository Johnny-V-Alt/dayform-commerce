"""Official PayPal Server SDK adapter. No card data or secrets are persisted.

Client initialization follows paypal/PayPal-Python-Server-SDK (2.4.0).
The SDK does not include Webhooks v1: verification uses PayPal's documented
verify-webhook-signature endpoint and the SDK's OAuth token provider.
"""
import json
from decimal import Decimal
from urllib.parse import urlsplit

import requests
from django.conf import settings
from paypalserversdk.api_helper import APIHelper
from paypalserversdk.configuration import Environment
from paypalserversdk.http.auth.o_auth_2 import ClientCredentialsAuthCredentials
from paypalserversdk.models.order_request import OrderRequest
from paypalserversdk.paypal_serversdk_client import PaypalServersdkClient


class GatewayError(Exception):
    pass


def configuration_error():
    if settings.PAYPAL_ENVIRONMENT not in ("sandbox", "live"):
        return "PayPal environment must be sandbox or live."
    if not settings.PAYPAL_CLIENT_ID or not settings.PAYPAL_CLIENT_SECRET:
        return "PayPal sandbox is not configured yet. The store owner must configure the PayPal application credentials."
    base = urlsplit(settings.PAYPAL_BASE_URL)
    if base.scheme not in ("https", "http") or not base.hostname or base.username or base.password or base.query or base.fragment or base.path not in ("", "/"):
        return "Configure a valid PayPal return origin."
    if settings.PAYPAL_ENVIRONMENT == "live":
        if settings.STOREFRONT_CHECKOUT_MODE != "live" or base.scheme != "https" or not settings.PAYPAL_WEBHOOK_ID or not settings.PAYPAL_MERCHANT_ID:
            return "Live PayPal requires live checkout rates, HTTPS, a webhook ID and a merchant ID."
    return ""


def validate_amount(amount, currency):
    # PayPal supported transaction currencies; merchant/country restrictions
    # still apply (notably CNY). Never silently convert a stored order's money.
    currencies = {"AUD", "BRL", "CAD", "CNY", "CZK", "DKK", "EUR", "HKD", "HUF", "ILS", "JPY", "MYR", "MXN", "TWD", "NZD", "NOK", "PHP", "PLN", "GBP", "RUB", "SGD", "SEK", "CHF", "THB", "USD"}
    amount = Decimal(amount)
    if currency not in currencies or not amount.is_finite() or amount <= 0:
        raise GatewayError("PayPal requires a positive amount in a supported currency.")
    if currency in {"HUF", "JPY", "TWD"} and amount != amount.to_integral_value():
        raise GatewayError("This PayPal currency requires a whole-number amount.")
    if amount != amount.quantize(Decimal("0.01")):
        raise GatewayError("This PayPal amount has too many decimal places.")


def amount_value(amount, currency):
    validate_amount(amount, currency)
    return str(int(amount)) if currency in {"HUF", "JPY", "TWD"} else f"{amount:.2f}"


def provider_invoice(payment):
    return f"DAYFORM-{payment.order.number}-{payment.id.hex[:8]}"


class PayPalGateway:
    def __init__(self, environment=None):
        error = configuration_error()
        if error:
            raise GatewayError(error)
        self.environment = environment or settings.PAYPAL_ENVIRONMENT
        if self.environment != settings.PAYPAL_ENVIRONMENT:
            raise GatewayError("This payment belongs to a different PayPal environment.")
        self.client = PaypalServersdkClient(
            client_credentials_auth_credentials=ClientCredentialsAuthCredentials(
                o_auth_client_id=settings.PAYPAL_CLIENT_ID,
                o_auth_client_secret=settings.PAYPAL_CLIENT_SECRET,
            ),
            environment=Environment.SANDBOX if self.environment == "sandbox" else Environment.PRODUCTION,
            timeout=15, max_retries=0,
        )

    @staticmethod
    def _call(method, options):
        try:
            response = method(options)
            data = json.loads(APIHelper.json_serialize(response.body))
            if not isinstance(data, dict):
                raise ValueError("Unexpected PayPal response")
            return data
        except Exception as exc:
            # SDK exceptions may contain request bodies or authentication data.
            raise GatewayError("PayPal could not confirm the request. Retry or check its status; do not assume payment failed.") from exc

    def create(self, payment):
        order = payment.order
        validate_amount(order.total_incl_tax, order.currency)
        unit = {
            "reference_id": str(payment.pk), "custom_id": str(payment.pk),
            "invoice_id": provider_invoice(payment),
            "description": f"DAYFORM order {order.number}",
            "amount": {"currency_code": order.currency, "value": amount_value(order.total_incl_tax, order.currency)},
        }
        address = order.shipping_address
        if address:
            unit["shipping"] = {"name": {"full_name": f"{address.first_name} {address.last_name}".strip()}, "address": {
                "address_line_1": address.line1, "address_line_2": " ".join(filter(None, [address.line2, address.line3])),
                "admin_area_2": address.line4, "admin_area_1": address.state,
                "postal_code": address.postcode, "country_code": address.country_id,
            }}
        if settings.PAYPAL_MERCHANT_ID:
            unit["payee"] = {"merchant_id": settings.PAYPAL_MERCHANT_ID}
        from django.urls import reverse
        context = {
            "brand_name": settings.STOREFRONT_BRAND, "user_action": "PAY_NOW",
            "shipping_preference": "SET_PROVIDED_ADDRESS" if address else "NO_SHIPPING",
            "return_url": settings.PAYPAL_BASE_URL + reverse("paypal-return", args=[payment.pk]),
            "cancel_url": settings.PAYPAL_BASE_URL + reverse("paypal-cancel", args=[payment.pk]),
        }
        body = OrderRequest.from_dictionary({"intent": "CAPTURE", "purchase_units": [unit], "payment_source": {"paypal": {"experience_context": context}}})
        return self._call(self.client.orders.create_order, {"body": body, "paypal_request_id": str(payment.create_request_id), "prefer": "return=representation"})

    def get_order(self, provider_id):
        return self._call(self.client.orders.get_order, {"id": provider_id})

    def capture(self, payment):
        return self._call(self.client.orders.capture_order, {"id": payment.provider_order_id, "paypal_request_id": str(payment.capture_request_id), "prefer": "return=representation"})

    def refund(self, refund):
        return self._call(self.client.payments.refund_captured_payment, {
            "capture_id": refund.payment.capture_id, "paypal_request_id": str(refund.pk), "prefer": "return=representation",
            "body": {"amount": {"currency_code": refund.payment.order.currency, "value": amount_value(refund.amount, refund.payment.order.currency)}, "invoice_id": str(refund.pk)},
        })

    def get_refund(self, provider_id):
        return self._call(self.client.payments.get_refund, {"refund_id": provider_id})

    def verify_webhook(self, headers, event):
        if not settings.PAYPAL_WEBHOOK_ID:
            raise GatewayError("Configure the PayPal webhook ID before accepting notifications.")
        names = {"auth_algo": "PAYPAL-AUTH-ALGO", "cert_url": "PAYPAL-CERT-URL", "transmission_id": "PAYPAL-TRANSMISSION-ID", "transmission_sig": "PAYPAL-TRANSMISSION-SIG", "transmission_time": "PAYPAL-TRANSMISSION-TIME"}
        if any(not headers.get(header) for header in names.values()):
            return False
        body = {name: headers[header] for name, header in names.items()}
        body.update(webhook_id=settings.PAYPAL_WEBHOOK_ID, webhook_event=event)
        host = "https://api-m.sandbox.paypal.com" if self.environment == "sandbox" else "https://api-m.paypal.com"
        try:
            token = self.client.oauth_2.fetch_token().access_token
            response = requests.post(host + "/v1/notifications/verify-webhook-signature", json=body,
                                     headers={"Authorization": f"Bearer {token}"}, timeout=15, allow_redirects=False)
            response.raise_for_status()
            return response.json().get("verification_status") == "SUCCESS"
        except Exception as exc:
            raise GatewayError("PayPal notification verification is temporarily unavailable.") from exc
