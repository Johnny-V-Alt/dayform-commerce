from decimal import Decimal

from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import override_settings
from oscar.core.loading import get_model

from store.checkout_forms import InternationalShippingAddressForm
from store.checkout_shipping import Repository
from store.models import CheckoutRecord, DeliveryService, TaxRule
from store.tests import IsolatedStoreTestCase


@override_settings(PAYPAL_CLIENT_ID="", PAYPAL_CLIENT_SECRET="")
class CheckoutTests(IsolatedStoreTestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("prepare_checkout_demo", verbosity=0)
        goods = get_model("catalogue", "ProductClass").objects.create(name="Checkout goods", requires_shipping=True, track_stock=True)
        partner = get_model("partner", "Partner").objects.create(name="Checkout supplier")
        cls.product = get_model("catalogue", "Product").objects.create(title="Checkout sample", product_class=goods, is_public=True)
        cls.stock = get_model("partner", "StockRecord").objects.create(product=cls.product, partner=partner, partner_sku="CHECKOUT-1", price=Decimal("19.99"), price_currency="CNY", num_in_stock=50)
        cls.admin = get_user_model().objects.create_superuser("checkout-admin", "checkout-admin@example.test", "test-only-admin")
        cls.service = DeliveryService.objects.get(charges__code="demo-international-standard")

    def address(self, **overrides):
        return {"first_name": "Demo", "last_name": "Buyer", "line1": "1 Demo Street", "line2": "", "line3": "", "line4": "San Francisco", "state": "CA", "postcode": "94105", "country": "US", "phone_number": "", "notes": "", **overrides}

    def start(self, quantity=2, **address):
        self.client.post(f"/basket/add/{self.product.pk}/", {"quantity": quantity})
        self.client.post("/checkout/", {"username": "checkout-guest@example.test", "options": "anonymous"})
        return self.client.post("/checkout/shipping-address/", self.address(**address), follow=True)

    def review(self, quantity=2, **address):
        self.start(quantity, **address)
        return self.client.post("/checkout/shipping-method/", {"method_code": f"delivery-{self.service.pk}"}, follow=True)

    def confirm(self, response):
        token = BeautifulSoup(response.content, "html.parser").select_one('[name="quote_token"]')["value"]
        return self.client.post("/checkout/preview/", {"action": "place_order", "quote_token": token}, follow=True)

    def test_international_rules_validate_state_postcode_and_preserve_local_address_fields(self):
        form = InternationalShippingAddressForm(self.address(state="California"))
        # The state selector uses canonical codes and rejects arbitrary values.
        self.assertFalse(form.is_valid())
        form = InternationalShippingAddressForm(self.address())
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["state"], "CA")
        for changed in ({"state": ""}, {"postcode": "SW1A 1AA"}, {"postcode": "10001"}, {"country": "CA"}):
            invalid = InternationalShippingAddressForm(self.address(**changed))
            self.assertFalse(invalid.is_valid(), changed)
        uk = InternationalShippingAddressForm(self.address(country="GB", state="", postcode="SW1A 1AA", line4="London"))
        self.assertTrue(uk.is_valid(), uk.errors)
        self.assertFalse(uk.fields["state"].required)

    def test_country_refresh_preserves_draft_without_advancing_checkout(self):
        self.start()
        response = self.client.post("/checkout/shipping-address/", {**self.address(country="GB", line1="Draft street", postcode=""), "refresh_country": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form"].initial["line1"], "Draft street")
        self.assertFalse(response.context["form"].is_bound)
        self.assertFalse(response.context["form"].fields["state"].required)

    def test_delivery_uses_oscar_order_and_item_charges_and_region_tax(self):
        response = self.review()
        self.assertEqual(response.status_code, 200)
        quote = response.context["checkout_quote"]
        self.assertEqual((quote["goods_net"], quote["shipping_net"], quote["goods_tax"], quote["shipping_tax"], quote["total"]), ("39.98", "34.00", "3.20", "2.72", "79.90"))
        self.assertContains(response, "TEST")
        self.assertContains(response, "79.90")

    def test_changed_address_clears_delivery_and_recalculates_region_rate(self):
        before = self.review().context["checkout_quote"]
        self.assertEqual(before["total"], "79.90")
        self.client.post("/checkout/shipping-address/", self.address(state="NY", line4="New York", postcode="10001"))
        response = self.client.get("/checkout/preview/")
        self.assertRedirects(response, "/checkout/shipping-method/", fetch_redirect_response=False)
        response = self.client.post("/checkout/shipping-method/", {"method_code": f"delivery-{self.service.pk}"}, follow=True)
        self.assertEqual(response.context["checkout_quote"]["total"], "79.16")

    def test_excluded_region_and_unconfigured_shipping_tax_have_no_free_fallback(self):
        response = self.start(state="HI", line4="Honolulu", postcode="96801")
        self.assertEqual(response.context["delivery_options"], [])
        self.assertContains(response, "We cannot quote this delivery")
        self.assertNotContains(response, "Continue to review")
        self.assertEqual(get_model("order", "Order").objects.count(), 0)
        TaxRule.objects.filter(category="shipping").update(active=False)
        response = self.start()
        self.assertEqual(response.context["delivery_options"], [])

    def test_missing_product_tax_rule_blocks_confirmation(self):
        TaxRule.objects.filter(category="standard").update(active=False)
        response = self.review()
        self.assertEqual(response.request["PATH_INFO"], "/checkout/shipping-method/")
        self.assertContains(response, "Tax cannot be calculated")
        self.assertEqual(get_model("order", "Order").objects.count(), 0)

    def test_free_shipping_threshold_uses_goods_before_tax(self):
        self.service.charges.free_shipping_threshold = Decimal("42")
        self.service.charges.save()
        quote = self.review().context["checkout_quote"]
        # Gross goods 43.18 crosses 42, net goods 39.98 does not.
        self.assertEqual(quote["shipping_net"], "34.00")
        quote = self.review(quantity=1).context["checkout_quote"]
        # review adds one more unit to the existing two: 59.97 net qualifies.
        self.assertEqual(quote["shipping_net"], "0.00")

    def test_tampered_method_and_inactive_service_are_rejected(self):
        self.start()
        invalid = self.client.post("/checkout/shipping-method/", {"method_code": "free-shipping"})
        self.assertEqual(invalid.status_code, 200)
        self.assertTrue(invalid.context["form"].errors)
        self.service.active = False
        self.service.save()
        response = self.client.post("/checkout/shipping-method/", {"method_code": f"delivery-{self.service.pk}"})
        self.assertTrue(response.context["form"].errors)

    def test_confirmation_captures_taxes_sku_and_snapshot_and_replay_creates_no_second_order(self):
        response = self.review()
        token = BeautifulSoup(response.content, "html.parser").select_one('[name="quote_token"]')["value"]
        placed = self.confirm(response)
        self.assertContains(placed, "Your test order is in")
        order = get_model("order", "Order").objects.get()
        self.assertEqual((order.total_incl_tax, order.total_excl_tax, order.shipping_incl_tax, order.shipping_excl_tax), (Decimal("79.90"), Decimal("73.98"), Decimal("36.72"), Decimal("34.00")))
        self.assertEqual(order.lines.get().partner_sku, "CHECKOUT-1")
        self.assertEqual(order.lines.get().line_price_incl_tax, Decimal("43.18"))
        self.assertEqual(order.checkout_record.snapshot["total"], "79.90")
        self.assertEqual(order.shipping_address.state, "CA")
        self.assertEqual(order.sources.count(), 0)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.num_allocated, 2)
        self.client.post("/checkout/preview/", {"action": "place_order", "quote_token": token})
        self.assertEqual(get_model("order", "Order").objects.count(), 1)
        TaxRule.objects.all().update(rate=Decimal("99"))
        order.refresh_from_db()
        self.assertEqual(order.total_incl_tax, Decimal("79.90"))
        self.assertEqual(order.checkout_record.snapshot["total"], "79.90")

    def test_changed_quote_and_missing_or_invalid_token_cannot_place_order(self):
        response = self.review()
        self.service.charges.price_per_order = Decimal("31")
        self.service.charges.save()
        changed = self.confirm(response)
        self.assertContains(changed, "Your order or quote changed")
        self.assertEqual(get_model("order", "Order").objects.count(), 0)
        for token in ("", "tampered"):
            result = self.client.post("/checkout/preview/", {"action": "place_order", "quote_token": token})
            self.assertContains(result, "confirmation expired")
            self.assertEqual(CheckoutRecord.objects.count(), 0)

    def test_current_stock_and_public_visibility_are_rechecked_before_placement(self):
        response = self.review()
        self.stock.num_in_stock = 1
        self.stock.save()
        self.assertEqual(self.confirm(response).request["PATH_INFO"], "/basket/")
        self.stock.num_in_stock = 50
        self.stock.save()
        self.product.is_public = False
        self.product.save()
        self.assertEqual(self.client.get("/checkout/preview/").status_code, 302)
        self.assertEqual(get_model("order", "Order").objects.count(), 0)

    def test_live_mode_excludes_demo_rules_and_never_places_an_unpaid_live_order(self):
        with override_settings(STOREFRONT_CHECKOUT_MODE="live"):
            response = self.start()
            self.assertEqual(response.context["delivery_options"], [])
            DeliveryService.objects.update(is_demo=False)
            TaxRule.objects.update(is_demo=False)
            response = self.client.post("/checkout/shipping-method/", {"method_code": f"delivery-{self.service.pk}"}, follow=True)
            self.assertContains(response, "PayPal payments are not configured yet")
            denied = self.confirm(response)
            self.assertContains(denied, "cannot accept a live order")
            self.assertEqual(get_model("order", "Order").objects.count(), 0)

    def test_admin_access_validation_and_persisted_configuration(self):
        self.assertEqual(self.client.get("/dashboard/checkout/").status_code, 302)
        user = get_user_model().objects.create_user("customer", password="test-only")
        self.client.force_login(user)
        self.assertEqual(self.client.get("/dashboard/checkout/").status_code, 302)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/dashboard/checkout/"), "Delivery services")
        data = {"name": "Test changed tax", "country": "US", "region": "CA", "category": "standard", "currency": "CNY", "rate": "9", "active": "on", "is_demo": "on"}
        rule = TaxRule.objects.get(country_id="US", region="CA", category="standard")
        self.assertEqual(self.client.post(f"/dashboard/checkout/tax/{rule.pk}/", data).status_code, 302)
        rule.refresh_from_db()
        self.assertEqual(rule.rate, Decimal("9"))
        data["rate"] = "-1"
        self.assertEqual(self.client.post(f"/dashboard/checkout/tax/{rule.pk}/", data).status_code, 200)
        rule.refresh_from_db()
        self.assertEqual(rule.rate, Decimal("9"))

    def test_saved_address_ownership_and_disabled_country_cannot_be_bypassed(self):
        self.client.force_login(self.admin)
        other = get_user_model().objects.create_user("other-address-owner")
        address = get_model("address", "UserAddress").objects.create(user=other, country_id="US", line1="1 Demo Street", line4="San Francisco", state="CA", postcode="94105")
        self.client.post(f"/basket/add/{self.product.pk}/", {"quantity": 1})
        self.assertEqual(self.client.post("/checkout/shipping-address/", {"address_id": address.pk, "action": "ship_to"}).status_code, 404)
        country = get_model("address", "Country").objects.get(pk="US")
        country.is_shipping_country = False
        country.save()
        self.assertFalse(InternationalShippingAddressForm(self.address()).is_valid())

    def test_rounding_preserves_order_line_and_price_breakdown_totals(self):
        self.stock.price = Decimal("0.05")
        self.stock.save()
        response = self.review(quantity=3)
        self.confirm(response)
        order = get_model("order", "Order").objects.get()
        line = order.lines.get()
        self.assertEqual(line.line_price_incl_tax, Decimal("0.16"))
        self.assertEqual(sum(item.price_incl_tax * item.quantity for item in line.prices.all()), line.line_price_incl_tax)
        self.assertEqual(sum(item.price_excl_tax * item.quantity for item in line.prices.all()), line.line_price_excl_tax)
        self.assertEqual(line.line_price_incl_tax + order.shipping_incl_tax, order.total_incl_tax)

    def test_weight_service_requires_positive_sku_weights_and_nonempty_bands(self):
        method = get_model("shipping", "WeightBased").objects.create(name="Test weight method")
        method.countries.add(get_model("address", "Country").objects.get(pk="US"))
        service = DeliveryService.objects.create(weight_method=method)
        self.start()
        basket = get_model("basket", "Basket").objects.get(status="Open")
        from oscar.apps.partner.strategy import Default
        basket.strategy = Default()
        address = InternationalShippingAddressForm(self.address())
        self.assertTrue(address.is_valid())
        self.assertNotIn(f"delivery-{service.pk}", [item.code for item in Repository().get_shipping_methods(basket, shipping_addr=address.instance)])
        get_model("shipping", "WeightBand").objects.create(method=method, upper_limit=Decimal("1"), charge=Decimal("20"))
        self.assertNotIn(f"delivery-{service.pk}", [item.code for item in Repository().get_shipping_methods(basket, shipping_addr=address.instance)])
        attribute = get_model("catalogue", "ProductAttribute").objects.create(product_class=self.product.product_class, name="Weight", code="weight", type="float")
        get_model("catalogue", "ProductAttributeValue").objects.create(product=self.product, attribute=attribute, value_float=0.2)
        methods = Repository().get_shipping_methods(basket, shipping_addr=address.instance)
        chosen = next(item for item in methods if item.code == f"delivery-{service.pk}")
        self.assertEqual(chosen.calculate(basket).excl_tax, Decimal("20"))

    def test_admin_delivery_form_updates_oscar_model_and_invalid_values_are_not_saved(self):
        self.client.force_login(self.admin)
        data = {"name": "Updated standard test", "description": "Updated test configuration", "countries": ["US", "GB"], "currency": "CNY", "pricing": "charges", "price_per_order": "40", "price_per_item": "2", "free_shipping_threshold": "300", "minimum_days": "6", "maximum_days": "10", "excluded_regions": "US-HI, US-AK", "active": "on", "is_demo": "on"}
        response = self.client.post(f"/dashboard/checkout/delivery/{self.service.pk}/", data)
        self.assertEqual(response.status_code, 302)
        self.service.charges.refresh_from_db()
        self.assertEqual(self.service.charges.price_per_order, Decimal("40"))
        data["price_per_order"] = "-2"
        self.assertEqual(self.client.post(f"/dashboard/checkout/delivery/{self.service.pk}/", data).status_code, 200)
        self.service.charges.refresh_from_db()
        self.assertEqual(self.service.charges.price_per_order, Decimal("40"))

    def test_discounted_amounts_and_captured_order_totals_match_with_native_offer(self):
        Offer = get_model("offer", "ConditionalOffer")
        Range = get_model("offer", "Range")
        product_range = Range.objects.create(name="Checkout offer range", includes_all_products=True)
        condition = get_model("offer", "Condition").objects.create(range=product_range, type="Count", value=1)
        benefit = get_model("offer", "Benefit").objects.create(range=product_range, type="Percentage", value=Decimal("10"))
        Offer.objects.create(name="Checkout ten percent test", offer_type="Site", condition=condition, benefit=benefit)
        response = self.review()
        quote = response.context["checkout_quote"]
        self.assertGreater(Decimal(quote["discount"]), 0)
        self.confirm(response)
        order = get_model("order", "Order").objects.get()
        self.assertEqual(order.total_incl_tax, Decimal(quote["total"]))
        self.assertEqual(sum(line.line_price_incl_tax for line in order.lines.all()) + order.shipping_incl_tax, order.total_incl_tax)
        self.assertEqual(order.discounts.count(), 1)

    def test_native_shipping_discount_and_order_totals_match(self):
        Range = get_model("offer", "Range")
        product_range = Range.objects.create(name="Shipping offer range", includes_all_products=True)
        condition = get_model("offer", "Condition").objects.create(range=product_range, type="Count", value=1)
        Benefit = get_model("offer", "Benefit")
        benefit = Benefit.objects.create(range=product_range, type=Benefit.SHIPPING_PERCENTAGE, value=Decimal("10"))
        get_model("offer", "ConditionalOffer").objects.create(name="Checkout shipping discount test", offer_type="Site", condition=condition, benefit=benefit)
        response = self.review()
        self.confirm(response)
        order = get_model("order", "Order").objects.get()
        snapshot = order.checkout_record.snapshot
        self.assertEqual(order.total_incl_tax, Decimal(snapshot["total"]))
        self.assertEqual(order.total_incl_tax, sum(line.line_price_incl_tax for line in order.lines.all()) + order.shipping_incl_tax)

    def test_destination_configuration_is_persisted_and_still_requires_a_quote(self):
        self.client.force_login(self.admin)
        response = self.client.post("/dashboard/checkout/countries/", {"countries": ["US", "GB", "CN", "CA"]})
        self.assertEqual(response.status_code, 302)
        country = get_model("address", "Country").objects.get(pk="CA")
        self.assertTrue(country.is_shipping_country)
        form = InternationalShippingAddressForm(self.address(country="CA", state="ON", line4="Toronto", postcode="M5V 2T6"))
        self.assertTrue(form.is_valid(), form.errors)
        response = self.start(country="CA", state="ON", line4="Toronto", postcode="M5V 2T6")
        self.assertEqual(response.context["delivery_options"], [])

    def test_explicit_zero_tax_and_free_delivery_are_valid_configurations(self):
        TaxRule.objects.update(rate=0)
        self.service.charges.price_per_order = 0
        self.service.charges.price_per_item = 0
        self.service.charges.save()
        self.stock.price = 0
        self.stock.save()
        response = self.review(quantity=1)
        self.assertEqual(response.context["checkout_quote"]["total"], "0.00")
        result = self.confirm(response)
        self.assertContains(result, "Your test order is in")
        self.assertEqual(get_model("order", "Order").objects.get().total_incl_tax, Decimal("0"))
