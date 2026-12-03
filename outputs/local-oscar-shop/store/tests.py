from decimal import Decimal
from copy import deepcopy
from tempfile import TemporaryDirectory
from base64 import b64decode

from django.conf import settings
from django.core.files.base import ContentFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from haystack import connections
from oscar.core.loading import get_model
from bs4 import BeautifulSoup
from PIL import Image as PillowImage


class IsolatedStoreTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        # Oscar updates Whoosh on Product.save(), even with Django's test DB.
        # Give both settings and Haystack's cached handler a disposable index.
        temporary_index = TemporaryDirectory(prefix="dayform-test-search-")
        cls.addClassCleanup(temporary_index.cleanup)
        temporary_media = TemporaryDirectory(prefix="dayform-test-media-")
        cls.addClassCleanup(temporary_media.cleanup)
        test_connections = deepcopy(settings.HAYSTACK_CONNECTIONS)
        test_connections["default"]["PATH"] = temporary_index.name
        override = override_settings(HAYSTACK_CONNECTIONS=test_connections, MEDIA_ROOT=temporary_media.name)
        override.enable()
        cls.addClassCleanup(override.disable)
        original_connections = connections.connections_info

        def restore_connections():
            connections.connections_info = original_connections
            connections.reload("default")

        cls.addClassCleanup(restore_connections)
        connections.connections_info = test_connections
        connections.reload("default")
        super().setUpClass()


class StorefrontTests(IsolatedStoreTestCase):
    @classmethod
    def setUpTestData(cls):
        Product = get_model("catalogue", "Product")
        ProductClass = get_model("catalogue", "ProductClass")
        Partner = get_model("partner", "Partner")
        StockRecord = get_model("partner", "StockRecord")
        product_class = ProductClass.objects.create(name="Test goods", slug="test-goods")
        partner = Partner.objects.create(name="Test supplier", code="tests")
        cls.product = Product.objects.create(title="Live catalogue object", product_class=product_class, is_public=True)
        cls.stock = StockRecord.objects.create(product=cls.product, partner=partner, partner_sku="LIVE-1", price_currency="CNY", price=Decimal("123.45"), num_in_stock=10)
        Product.objects.create(title="Private sample never shown", product_class=product_class, is_public=False)

    def test_home_shows_live_catalogue_and_updated_price_but_not_private_products(self):
        response = self.client.get("/", HTTP_ACCEPT_LANGUAGE="zh-CN")
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "store/home.html")
        self.assertContains(response, "Live catalogue object")
        self.assertContains(response, "123.45")
        self.assertNotContains(response, "Private sample never shown")
        self.stock.price = Decimal("135.70")
        self.stock.save()
        self.assertContains(self.client.get("/"), "135.70")

    def test_product_titles_are_escaped_in_homepage(self):
        self.product.title = '<script>alert("sample")</script>'
        self.product.save()
        response = self.client.get("/")
        self.assertNotContains(response, '<script>alert("sample")</script>')
        self.assertContains(response, "&lt;script&gt;")

    def test_search_returns_an_actual_product_link(self):
        self.product.save()
        response = self.client.get("/search/", {"q": "catalogue"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.product.get_absolute_url())
        self.assertContains(response, "Live catalogue object")

    def test_frontend_default_language_respects_explicit_choice_and_dashboard(self):
        english = self.client.get("/", HTTP_ACCEPT_LANGUAGE="zh-CN")
        self.assertEqual(english.wsgi_request.LANGUAGE_CODE, "en-gb")
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "zh-hans"
        chosen = self.client.get("/", HTTP_ACCEPT_LANGUAGE="en-US")
        self.assertEqual(chosen.wsgi_request.LANGUAGE_CODE, "zh-hans")
        del self.client.cookies[settings.LANGUAGE_COOKIE_NAME]
        dashboard = self.client.get("/dashboard/login/", HTTP_ACCEPT_LANGUAGE="zh-CN")
        self.assertEqual(dashboard.wsgi_request.LANGUAGE_CODE, "zh-hans")
        self.assertNotContains(dashboard, "store/css/theme.css")

    def test_information_pages_and_root_named_route(self):
        self.assertEqual(reverse("home"), "/")
        for name in ("store-about", "store-faq", "store-information"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_add_to_basket_remains_post_only_and_csrf_protected(self):
        path = reverse("basket:add", kwargs={"pk": self.product.pk})
        self.assertEqual(self.client.get(path).status_code, 405)
        protected = Client(enforce_csrf_checks=True)
        self.assertEqual(protected.post(path, {"quantity": 1}).status_code, 403)

    def test_product_detail_reads_editable_attributes_and_live_price(self):
        Attribute = get_model("catalogue", "ProductAttribute")
        material = Attribute.objects.create(product_class=self.product.product_class, name="Materials", code="materials", type="text")
        material.save_value(self.product, "Ceramic sample")
        response = self.client.get(self.product.get_absolute_url())
        self.assertContains(response, "Ceramic sample")
        self.assertContains(response, "123.45")
        self.assertContains(response, 'name="quantity"')
        self.assertContains(response, 'type="number"')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        material.save_value(self.product, "Updated material from dashboard")
        self.stock.price = Decimal("135.70")
        self.stock.save()
        response = self.client.get(self.product.get_absolute_url())
        self.assertContains(response, "Updated material from dashboard")
        self.assertContains(response, "135.70")
        self.assertNotContains(response, "Ceramic sample")

    def test_product_detail_escapes_attribute_text(self):
        attribute = get_model("catalogue", "ProductAttribute").objects.create(product_class=self.product.product_class, name="Materials", code="materials", type="text")
        attribute.save_value(self.product, '<img src=x onerror="alert(1)">')
        response = self.client.get(self.product.get_absolute_url())
        self.assertNotContains(response, '<img src=x onerror="alert(1)">')
        self.assertContains(response, "&lt;img")

    def test_product_gallery_uses_database_images_and_captions(self):
        image_data = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=")
        Image = get_model("catalogue", "ProductImage")
        for index, caption in enumerate(("Studio view", "Lifestyle view")):
            Image.objects.create(product=self.product, original=ContentFile(image_data, name=f"view-{index}.png"), caption=caption, display_order=index)
        response = self.client.get(self.product.get_absolute_url())
        self.assertContains(response, "Studio view")
        self.assertContains(response, "Lifestyle view")
        self.assertContains(response, "Image 1 of 2")
        self.assertContains(response, "data-gallery-thumb", count=2)
        self.assertContains(response, '<dialog class="pdp-image-dialog"')
        main = BeautifulSoup(response.content, "html.parser").select_one("[data-gallery-main]")
        self.assertTrue(main["src"].startswith(settings.MEDIA_URL))
        with PillowImage.open(settings.MEDIA_ROOT + "/" + main["src"].removeprefix(settings.MEDIA_URL)) as image:
            self.assertEqual(image.format, "WEBP")

    def test_detail_quantity_reaches_real_basket_and_excess_stock_is_rejected(self):
        path = reverse("basket:add", kwargs={"pk": self.product.pk})
        response = self.client.post(path, {"quantity": 3}, HTTP_REFERER="http://testserver" + self.product.get_absolute_url(), follow=True)
        self.assertEqual(response.status_code, 200)
        Line = get_model("basket", "Line")
        line = Line.objects.get(product=self.product, basket__status="Open")
        self.assertEqual(line.quantity, 3)
        response = self.client.post(path, {"quantity": 20}, HTTP_REFERER="http://testserver" + self.product.get_absolute_url(), follow=True)
        self.assertEqual(response.status_code, 200)
        line.refresh_from_db()
        self.assertEqual(line.quantity, 3)
        self.assertContains(response, "Please check your selection.")

    def test_detail_sold_out_and_missing_image_states(self):
        self.stock.num_in_stock = 0
        self.stock.save()
        response = self.client.get(self.product.get_absolute_url())
        self.assertContains(response, "Out of stock")
        self.assertContains(response, "Product image coming soon")
        self.assertNotContains(response, 'id="add_to_basket_form"')
        self.assertNotContains(response, "<dialog")

    def make_variant_family(self):
        Product = get_model("catalogue", "Product")
        Attribute = get_model("catalogue", "ProductAttribute")
        Stock = get_model("partner", "StockRecord")
        colour = Attribute.objects.create(product_class=self.product.product_class, name="Colour", code="colour", type="text")
        hex_attribute = Attribute.objects.create(product_class=self.product.product_class, name="Swatch", code="colour_hex", type="text")
        parent = Product.objects.create(title="Variant test mug", structure=Product.PARENT, product_class=self.product.product_class, is_public=True)
        children = {}
        for label, price, stock, public in (("Forest", "59.00", 8, True), ("Cream", "69.00", 3, True), ("Terracotta", "79.00", 0, True), ("Private", "9.00", 4, False)):
            child = Product.objects.create(title="Variant test mug - " + label, parent=parent, structure=Product.CHILD, is_public=public)
            colour.save_value(child, label)
            hex_attribute.save_value(child, "#244d3b" if label == "Forest" else "#e5d8be")
            record = Stock.objects.create(product=child, partner=self.stock.partner, partner_sku="VARIANT-" + label, price_currency="CNY", price=Decimal(price), num_in_stock=stock)
            children[label] = (child, record)
        return parent, children

    def test_parent_requires_selection_and_uses_lowest_public_price(self):
        parent, children = self.make_variant_family()
        # A lower-priced published child changes the actual displayed minimum.
        children["Cream"][1].price = Decimal("49.00")
        children["Cream"][1].save()
        response = self.client.get(parent.get_absolute_url())
        soup = BeautifulSoup(response.content, "html.parser")
        self.assertEqual(len(soup.select(".pdp-variant-option")), 3)
        self.assertIn("49.00", soup.select_one(".pdp-price").get_text())
        self.assertIn("From", soup.select_one(".pdp-price").get_text())
        self.assertNotContains(response, "Variant test mug - Private")
        self.assertNotContains(response, 'id="add_to_basket_form"')
        self.assertContains(response, "Select an option first")

    def test_selected_variant_has_matching_price_sku_and_parent_form(self):
        parent, children = self.make_variant_family()
        child, stock = children["Cream"]
        response = self.client.get(child.get_absolute_url())
        soup = BeautifulSoup(response.content, "html.parser")
        self.assertIn("69.00", soup.select_one(".pdp-price").get_text())
        self.assertIn("VARIANT-Cream", soup.select_one(".pdp-sku").get_text())
        self.assertIn("Cream", soup.select_one('.pdp-variant-option[aria-current="page"]').get_text())
        form = soup.select_one("#add_to_basket_form")
        self.assertEqual(form["action"], reverse("basket:add", kwargs={"pk": parent.pk}))
        self.assertEqual(form.select_one('[name="child_id"]')["value"], str(child.pk))

    def test_variant_inherits_parent_rich_description_without_showing_html_tags(self):
        parent, children = self.make_variant_family()
        parent.description = "<p>A shared <strong>ceramic</strong> description.</p>"
        parent.save()
        response = self.client.get(children["Cream"][0].get_absolute_url())
        soup = BeautifulSoup(response.content, "html.parser")
        content = soup.select_one(".pdp-description-copy")
        self.assertEqual(content.strong.get_text(), "ceramic")
        self.assertNotIn("<p>", content.get_text())

    def test_variant_basket_and_order_keep_child_sku_price_and_stock(self):
        from oscar.apps.partner.strategy import Selector
        from oscar.apps.shipping.methods import Free
        from oscar.apps.checkout.calculators import OrderTotalCalculator
        from oscar.apps.order.utils import OrderCreator
        parent, children = self.make_variant_family()
        cream, cream_stock = children["Cream"]
        forest, forest_stock = children["Forest"]
        path = reverse("basket:add", kwargs={"pk": parent.pk})
        self.client.post(path, {"child_id": cream.pk, "quantity": 2, "price": "0.01", "currency": "USD"})
        self.client.post(path, {"child_id": forest.pk, "quantity": 1})
        lines = get_model("basket", "Line").objects.filter(basket__status="Open").order_by("id")
        self.assertEqual(lines.count(), 2)
        cream_line = lines.get(product=cream)
        self.assertEqual(cream_line.stockrecord_id, cream_stock.pk)
        self.assertEqual(cream_line.price_incl_tax, Decimal("69.00"))
        basket = cream_line.basket
        basket.strategy = Selector().strategy()
        shipping = Free()
        charge = shipping.calculate(basket)
        total = OrderTotalCalculator().calculate(basket, shipping_charge=charge)
        order = OrderCreator().place_order(basket=basket, total=total, shipping_method=shipping, shipping_charge=charge, guest_email="variant-test@example.test")
        self.assertEqual(order.total_incl_tax, Decimal("197.00"))
        self.assertEqual(order.currency, "CNY")
        ordered = order.lines.get(product=cream)
        self.assertEqual((ordered.partner_sku, ordered.quantity, ordered.line_price_incl_tax), ("VARIANT-Cream", 2, Decimal("138.00")))
        cream_stock.refresh_from_db()
        forest_stock.refresh_from_db()
        self.assertEqual(cream_stock.num_allocated, 2)
        self.assertEqual(forest_stock.num_allocated, 1)

    def test_foreign_private_and_missing_variant_selection_are_rejected(self):
        parent, children = self.make_variant_family()
        path = reverse("basket:add", kwargs={"pk": parent.pk})
        for selected in (self.product.pk, children["Private"][0].pk, None, "not-an-id"):
            data = {"quantity": 1}
            if selected is not None:
                data["child_id"] = selected
            self.client.post(path, data)
            self.assertFalse(get_model("basket", "Line").objects.exists())
        self.assertEqual(self.client.post(reverse("basket:add", kwargs={"pk": children["Private"][0].pk}), {"quantity": 1}).status_code, 404)

    def test_variant_sold_out_and_cumulative_stock_limit_are_enforced(self):
        parent, children = self.make_variant_family()
        sold_out = children["Terracotta"][0]
        response = self.client.get(sold_out.get_absolute_url())
        self.assertContains(response, "Out of stock")
        self.assertNotContains(response, 'id="add_to_basket_form"')
        path = reverse("basket:add", kwargs={"pk": parent.pk})
        self.client.post(path, {"child_id": sold_out.pk, "quantity": 1})
        self.assertFalse(get_model("basket", "Line").objects.exists())
        cream = children["Cream"][0]
        self.client.post(path, {"child_id": cream.pk, "quantity": 2})
        response = self.client.post(path, {"child_id": cream.pk, "quantity": 2}, HTTP_REFERER="http://testserver" + cream.get_absolute_url(), follow=True)
        self.assertContains(response, "Please check your selection.")
        self.assertEqual(get_model("basket", "Line").objects.get(product=cream).quantity, 2)

    def test_catalogue_combines_colour_and_price_on_the_same_sku(self):
        parent, children = self.make_variant_family()
        response = self.client.get("/catalogue/", {"colour": "Cream", "min_price": "70", "max_price": "90"})
        self.assertEqual(response.context["paginator"].count, 0)
        response = self.client.get("/catalogue/", {"colour": "Cream", "min_price": "60", "max_price": "75"})
        self.assertEqual(response.context["paginator"].count, 1)
        self.assertEqual(response.context["products"][0].pk, parent.pk)
        self.assertContains(response, children["Cream"][0].get_absolute_url())
        self.assertContains(response, "69.00")
        self.assertNotContains(response, "Variant test mug - Private")
        self.assertNotContains(response, 'value="Private"')

    def test_catalogue_stock_filter_uses_allocations_and_updates_immediately(self):
        parent, children = self.make_variant_family()
        record = children["Cream"][1]
        record.num_allocated = 3
        record.save()
        response = self.client.get("/catalogue/", {"colour": "Cream", "in_stock": "on"})
        self.assertEqual(response.context["paginator"].count, 0)
        self.assertEqual(self.client.get("/catalogue/", {"colour": "Cream"}).context["paginator"].count, 1)
        record.num_in_stock = 4
        record.save()
        self.assertEqual(self.client.get("/catalogue/", {"colour": "Cream", "in_stock": "on"}).context["paginator"].count, 1)

    @override_settings(STOREFRONT_PRODUCTS_PER_PAGE=50)
    def test_catalogue_sorts_by_actual_family_price_and_hides_child_duplicates(self):
        parent, children = self.make_variant_family()
        response = self.client.get("/catalogue/", {"sort": "price-asc"})
        self.assertEqual([product.pk for product in response.context["products"]], [parent.pk, self.product.pk])
        response = self.client.get("/catalogue/", {"sort": "price-desc"})
        self.assertEqual([product.pk for product in response.context["products"]], [self.product.pk, parent.pk])
        self.assertEqual(response.context["paginator"].count, 2)

    def test_category_browsing_is_real_distinct_and_public(self):
        Category = get_model("catalogue", "Category")
        ProductCategory = get_model("catalogue", "ProductCategory")
        root = Category.add_root(name="Public test category", slug="public-test-category")
        child = root.add_child(name="Desk", slug="desk")
        ProductCategory.objects.create(product=self.product, category=root)
        ProductCategory.objects.create(product=self.product, category=child)
        response = self.client.get(root.get_absolute_url())
        self.assertEqual(response.context["paginator"].count, 1)
        self.assertContains(self.client.get(child.get_absolute_url()), "Live catalogue object")
        private = Category.add_root(name="Hidden category", slug="hidden-category", is_public=False)
        self.assertEqual(self.client.get(private.get_absolute_url()).status_code, 404)
        self.assertNotContains(self.client.get("/catalogue/"), "Hidden category")
        wrong_path = child.get_absolute_url().replace("/desk_", "/wrong-slug_")
        redirected = self.client.get(wrong_path + "?sort=price-desc")
        self.assertEqual(redirected.status_code, 301)
        self.assertIn("sort=price-desc", redirected["Location"])

    @override_settings(STOREFRONT_PRODUCTS_PER_PAGE=1)
    def test_catalogue_pagination_preserves_filter_and_sort_parameters(self):
        from urllib.parse import parse_qs, urlsplit
        self.make_variant_family()
        response = self.client.get("/catalogue/", {"min_price": "0", "sort": "price-desc"})
        soup = BeautifulSoup(response.content, "html.parser")
        next_link = next(link for link in soup.select(".catalogue-pagination a") if link.get_text(strip=True) == "Next")
        params = parse_qs(urlsplit(next_link["href"]).query)
        self.assertEqual(params["page"], ["2"])
        self.assertEqual(params["sort"], ["price-desc"])
        self.assertEqual(params["min_price"], ["0"])
        response = self.client.get(next_link["href"])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page_obj"].number, 2)
        self.assertEqual(self.client.get("/catalogue/", {"page": "invalid"}).status_code, 200)

    def test_catalogue_rejects_invalid_filters_without_crashing(self):
        for params in ({"min_price": "100", "max_price": "20"}, {"min_price": "NaN"}, {"colour": "not-published"}, {"sort": "unknown"}):
            with self.subTest(params=params):
                response = self.client.get("/catalogue/", params)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["filter_form"].errors)
                self.assertEqual(response.context["paginator"].count, 0)
                self.assertContains(response, "Please check the filters below.")

    def test_catalogue_search_and_empty_state_use_live_variant_data(self):
        parent, children = self.make_variant_family()
        response = self.client.get("/search/", {"q": "VARIANT-Cream", "min_price": "60"})
        self.assertEqual(response.context["paginator"].count, 1)
        self.assertContains(response, children["Cream"][0].get_absolute_url())
        response = self.client.get("/search/", {"q": "does-not-exist"})
        self.assertContains(response, "No matches this time.")
        self.assertContains(response, "Reset this view")
        self.assertEqual(response.context["paginator"].count, 0)

    def test_catalogue_uses_first_stock_record_and_excludes_other_currencies_from_price_filters(self):
        Stock = get_model("partner", "StockRecord")
        Stock.objects.create(product=self.product, partner=self.stock.partner, partner_sku="SECOND-RECORD", price_currency="CNY", price=Decimal("1.00"), num_in_stock=3)
        self.assertEqual(self.client.get("/catalogue/", {"max_price": "10"}).context["paginator"].count, 0)
        self.stock.price_currency = "USD"
        self.stock.save()
        self.assertEqual(self.client.get("/catalogue/", {"min_price": "0"}).context["paginator"].count, 0)

    def cart_payload(self, formset=None):
        if formset is None:
            formset = self.client.get(reverse("basket:summary")).context["formset"]
        prefix = formset.prefix
        data = {f"{prefix}-TOTAL_FORMS": str(formset.total_form_count()), f"{prefix}-INITIAL_FORMS": str(formset.initial_form_count()), f"{prefix}-MIN_NUM_FORMS": "0", f"{prefix}-MAX_NUM_FORMS": "1000"}
        for form in formset:
            data[form.add_prefix("id")] = str(form.instance.pk)
            if "quantity" in form.fields:
                data[form.add_prefix("quantity")] = str(form.instance.quantity)
        return data

    def add_cart_sample(self, quantity=2):
        self.client.post(reverse("basket:add", kwargs={"pk": self.product.pk}), {"quantity": quantity})
        return get_model("basket", "Line").objects.get(product=self.product, basket__status="Open")

    def test_cart_update_persists_quantity_and_server_totals(self):
        line = self.add_cart_sample()
        data = self.cart_payload()
        data["form-0-quantity"] = "3"
        response = self.client.post(reverse("basket:summary"), data, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["cart_valid"])
        self.assertIn("370.35", payload["content_html"])
        self.assertIn("Subtotal · 3 saved", payload["content_html"])
        line.refresh_from_db()
        self.assertEqual(line.quantity, 3)

    def test_cart_rejected_quantity_keeps_saved_subtotal_and_editable_input(self):
        line = self.add_cart_sample()
        data = self.cart_payload()
        data["form-0-quantity"] = "99"
        response = self.client.post(reverse("basket:summary"), data, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        payload = response.json()
        self.assertFalse(payload["cart_valid"])
        soup = BeautifulSoup(payload["content_html"], "html.parser")
        self.assertEqual(soup.select_one('[name="form-0-quantity"]')["value"], "99")
        self.assertIn("246.90", soup.select_one(".cart-line-subtotal").get_text())
        self.assertIn("2 saved", soup.select_one(".cart-line-subtotal").get_text())
        self.assertIsNotNone(soup.select_one(".cart-error-summary"))
        self.assertIsNotNone(soup.select_one(".cart-checkout[disabled]"))
        line.refresh_from_db()
        self.assertEqual(line.quantity, 2)

    def test_cart_blank_and_fractional_input_do_not_accidentally_remove_items(self):
        line = self.add_cart_sample()
        for value in ("", "2.5", "-1"):
            data = self.cart_payload()
            data["form-0-quantity"] = value
            response = self.client.post(reverse("basket:summary"), data)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Please check your basket.")
            line.refresh_from_db()
            self.assertEqual(line.quantity, 2)

    def test_cart_stock_change_blocks_checkout_and_allows_removal(self):
        line = self.add_cart_sample()
        self.stock.num_in_stock = 1
        self.stock.save()
        response = self.client.get(reverse("basket:summary"))
        self.assertFalse(response.context["can_checkout"])
        self.assertContains(response, "maximum of 1")
        data = self.cart_payload()
        data["form-0-DELETE"] = "on"
        response = self.client.post(reverse("basket:summary"), data, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertIn("Your basket is empty.", response.json()["content_html"])
        self.assertFalse(get_model("basket", "Line").objects.filter(pk=line.pk).exists())

    def test_cart_price_changes_and_zero_price_are_rendered_truthfully(self):
        self.add_cart_sample()
        self.stock.price = Decimal("135.70")
        self.stock.save()
        response = self.client.get(reverse("basket:summary"))
        self.assertContains(response, "135.70")
        self.assertContains(response, "271.40")
        self.assertContains(response, "has increased")
        self.stock.price = Decimal("0.00")
        self.stock.save()
        response = self.client.get(reverse("basket:summary"))
        self.assertTrue(response.context["can_checkout"])
        self.assertContains(response, "0.00")

    def test_cart_missing_price_has_no_misleading_total_and_can_be_removed(self):
        self.add_cart_sample()
        self.stock.price = None
        self.stock.save()
        response = self.client.get(reverse("basket:summary"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["can_checkout"])
        self.assertContains(response, "A complete total is unavailable")
        data = self.cart_payload()
        data["form-0-DELETE"] = "on"
        response = self.client.post(reverse("basket:summary"), data, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertIn("Your basket is empty.", response.json()["content_html"])

    def test_cart_update_rejects_other_basket_line_and_stale_line(self):
        from oscar.apps.partner.strategy import Selector
        line = self.add_cart_sample()
        other = get_model("basket", "Basket").objects.create()
        other.strategy = Selector().strategy()
        foreign_line, _ = other.add_product(self.product, 1)
        data = self.cart_payload()
        data["form-0-id"] = str(foreign_line.pk)
        data["form-0-quantity"] = "4"
        response = self.client.post(reverse("basket:summary"), data)
        self.assertEqual(response.status_code, 200)
        foreign_line.refresh_from_db()
        line.refresh_from_db()
        self.assertEqual((foreign_line.quantity, line.quantity), (1, 2))
        self.assertContains(response, "Your basket changed")
        data = self.cart_payload()
        line.delete()
        response = self.client.post(reverse("basket:summary"), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Your basket changed")

    def test_cart_native_and_ajax_checkout_save_before_redirect(self):
        line = self.add_cart_sample()
        data = self.cart_payload()
        data.update({"form-0-quantity": "3", "checkout": "1"})
        response = self.client.post(reverse("basket:summary"), data)
        self.assertRedirects(response, reverse("checkout:index"), fetch_redirect_response=False)
        line.refresh_from_db()
        self.assertEqual(line.quantity, 3)
        data["form-0-quantity"] = "99"
        response = self.client.post(reverse("basket:summary"), data, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertNotIn("checkout_url", response.json())
        data["form-0-quantity"] = "2"
        response = self.client.post(reverse("basket:summary"), data, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(response.json()["checkout_url"], reverse("checkout:index"))

    def test_cart_selected_variant_sku_options_and_subtotals_remain_separate(self):
        parent, children = self.make_variant_family()
        for name, quantity in (("Forest", 1), ("Cream", 2)):
            self.client.post(reverse("basket:add", kwargs={"pk": parent.pk}), {"child_id": children[name][0].pk, "quantity": quantity})
        response = self.client.get(reverse("basket:summary"))
        self.assertContains(response, "VARIANT-Forest")
        self.assertContains(response, "VARIANT-Cream")
        self.assertContains(response, "197.00")
        self.assertContains(response, "Colour:")
        self.assertContains(response, "138.00")

    def test_cart_save_for_later_and_native_restore(self):
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.create_user(username="cart-user", password="local-test-only")
        self.client.force_login(user)
        self.add_cart_sample()
        data = self.cart_payload()
        data["form-0-save_for_later"] = "on"
        response = self.client.post(reverse("basket:summary"), data, follow=True)
        self.assertContains(response, "Saved for later")
        saved = response.context["saved_formset"]
        data = self.cart_payload(saved)
        data["saved-0-move_to_basket"] = "on"
        response = self.client.post(reverse("basket:saved"), data, follow=True)
        self.assertContains(response, "246.90")
        self.assertEqual(get_model("basket", "Line").objects.get(product=self.product, basket__status="Open").quantity, 2)

    def test_cart_can_remove_one_line_while_retaining_another_invalid_edit(self):
        parent, children = self.make_variant_family()
        for name in ("Forest", "Cream"):
            self.client.post(reverse("basket:add", kwargs={"pk": parent.pk}), {"child_id": children[name][0].pk, "quantity": 1})
        data = self.cart_payload()
        data.update({"form-0-DELETE": "on", "form-1-quantity": "99"})
        response = self.client.post(reverse("basket:summary"), data, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(response.status_code, 200)
        soup = BeautifulSoup(response.json()["content_html"], "html.parser")
        self.assertFalse(get_model("basket", "Line").objects.filter(product=children["Forest"][0]).exists())
        self.assertEqual(get_model("basket", "Line").objects.get(product=children["Cream"][0]).quantity, 1)
        self.assertEqual(soup.select_one('[data-cart-quantity]')["value"], "99")
        self.assertIn("69.00", soup.select_one(".cart-line-subtotal").get_text())
