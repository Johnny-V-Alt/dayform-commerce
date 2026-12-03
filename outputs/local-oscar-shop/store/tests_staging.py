from io import BytesIO
from unittest.mock import Mock
from django.test import SimpleTestCase, override_settings
from oscar.core.loading import get_model
from bs4 import BeautifulSoup
from store.staging_gateway import callback_only, MAX_BODY
from store.tests import IsolatedStoreTestCase
from store import tests_paypal as fixtures


class CallbackGatewayTests(SimpleTestCase):
    def request(self, app, path, method="GET", **extra):
        response = {}
        environ = {"PATH_INFO": path, "REQUEST_METHOD": method, "QUERY_STRING": "", "CONTENT_LENGTH": "0", "wsgi.input": BytesIO(), **extra}
        def start(status, headers, exc_info=None):
            response.update(status=status, headers=dict(headers))
        response["body"] = b"".join(callback_only(app)(environ, start))
        return response

    def test_only_the_exact_callback_path_is_forwarded(self):
        app = Mock(return_value=[])
        for path in ("/", "/dashboard/", "/catalogue/", "/.env", "/payments/paypal/webhook/../", "/payments/paypal/webhook//"):
            self.assertTrue(self.request(app, path, "POST")["status"].startswith("404"))
        app.assert_not_called()

    def test_health_probe_does_not_touch_the_django_application(self):
        app = Mock(return_value=[])
        self.assertTrue(self.request(app, "/health/callback/")["status"].startswith("200"))
        app.assert_not_called()

    def test_callback_rejects_get_queries_and_oversized_bodies(self):
        app = Mock(return_value=[])
        self.assertTrue(self.request(app, "/payments/paypal/webhook/")["status"].startswith("405"))
        self.assertTrue(self.request(app, "/payments/paypal/webhook/", "POST", QUERY_STRING="next=/dashboard/")["status"].startswith("404"))
        self.assertTrue(self.request(app, "/payments/paypal/webhook/", "POST", CONTENT_LENGTH=str(MAX_BODY+1))["status"].startswith("413"))
        self.assertTrue(self.request(app, "/payments/paypal/webhook/", "POST", CONTENT_LENGTH="bad")["status"].startswith("400"))
        app.assert_not_called()

    def test_public_authentication_headers_and_set_cookie_are_not_forwarded(self):
        captured = {}
        def app(environ, start_response):
            captured.update(environ)
            start_response("400 Bad Request", [("Content-Type", "text/plain"), ("Set-Cookie", "private=value"), ("Location", "/dashboard/")])
            return [b"invalid"]
        response = self.request(app, "/payments/paypal/webhook/", "POST", HTTP_HOST="public.example", HTTP_COOKIE="secret", HTTP_AUTHORIZATION="secret",
                                HTTP_X_FORWARDED_HOST="evil.example", HTTP_PAYPAL_TRANSMISSION_ID="test-id")
        self.assertEqual(captured["HTTP_HOST"], "127.0.0.1:8003")
        for key in ("HTTP_COOKIE", "HTTP_AUTHORIZATION", "HTTP_X_FORWARDED_HOST"):
            self.assertNotIn(key, captured)
        self.assertEqual(captured["HTTP_PAYPAL_TRANSMISSION_ID"], "test-id")
        self.assertNotIn("Set-Cookie", response["headers"])
        self.assertNotIn("Location", response["headers"])


@override_settings(**fixtures.SANDBOX, STOREFRONT_REQUIRE_PAYPAL=True)
class PayPalRequiredTests(IsolatedStoreTestCase):
    address = fixtures.PayPalTests.address
    start = fixtures.PayPalTests.start
    review = fixtures.PayPalTests.review
    pending = fixtures.PayPalTests.pending

    @classmethod
    def setUpTestData(cls):
        fixtures.PayPalTests.setUpTestData.__func__(cls)

    def test_no_payment_submission_is_hidden_and_rejected_without_inventory_allocation(self):
        response = self.review()
        self.assertNotContains(response, 'id="place-order"')
        token = response.context["quote_token"]
        rejected = self.client.post("/checkout/preview/", {"action": "place_order", "quote_token": token})
        self.assertContains(rejected, "requires PayPal sandbox")
        self.assertFalse(get_model("order", "Order").objects.exists())
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.num_allocated or 0, 0)

    def test_configured_paypal_still_creates_only_an_unpaid_order(self):
        payment = self.pending()
        self.assertEqual(payment.status, "created")
        self.assertEqual(payment.order.sources.count(), 0)

    @override_settings(PAYPAL_CLIENT_SECRET="")
    def test_missing_credentials_cannot_be_bypassed_with_paypal_post(self):
        response = self.review()
        token = response.context["quote_token"]
        rejected = self.client.post("/checkout/preview/", {"action": "place_order", "payment_method": "paypal", "quote_token": token})
        self.assertEqual(rejected.status_code, 200)
        self.assertFalse(get_model("order", "Order").objects.exists())
