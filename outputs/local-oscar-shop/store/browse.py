"""Database-backed catalogue queries, using Oscar's products and stock records."""
from urllib.parse import unquote

from django import forms
from django.conf import settings
from django.db.models import Case, DecimalField, F, IntegerField, OuterRef, Q, Subquery, Value, When
from django.db.models.functions import Coalesce
from django.http import HttpResponsePermanentRedirect
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views.generic import ListView
from oscar.core.loading import get_model

Product = get_model("catalogue", "Product")
Category = get_model("catalogue", "Category")
Stock = get_model("partner", "StockRecord")
AttributeValue = get_model("catalogue", "ProductAttributeValue")
SORT_CHOICES = [("featured", "Featured"), ("price-asc", "Price: low to high"), ("price-desc", "Price: high to low"), ("newest", "Newest"), ("title", "Name: A to Z")]


class BrowseForm(forms.Form):
    q = forms.CharField(required=False, max_length=100, label="Search products")
    min_price = forms.DecimalField(required=False, min_value=0, max_digits=12, decimal_places=2, label="Minimum price")
    max_price = forms.DecimalField(required=False, min_value=0, max_digits=12, decimal_places=2, label="Maximum price")
    in_stock = forms.BooleanField(required=False, label="In stock only")
    colour = forms.MultipleChoiceField(required=False, widget=forms.CheckboxSelectMultiple, label="Colour")
    sort = forms.ChoiceField(required=False, choices=SORT_CHOICES, label="Sort by")

    def __init__(self, *args, colours=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["colour"].choices = [(colour, colour) for colour in colours]

    def clean(self):
        data = super().clean()
        lower, upper = data.get("min_price"), data.get("max_price")
        if lower is not None and upper is not None and lower > upper:
            raise forms.ValidationError("Minimum price must not exceed maximum price.")
        return data


def query_url(request, **changes):
    params = request.GET.copy()
    params.pop("page", None)
    for key, value in changes.items():
        params.pop(key, None)
        if isinstance(value, (list, tuple)):
            if value:
                params.setlist(key, value)
        elif value not in (None, ""):
            params[key] = str(value)
    query = params.urlencode()
    return request.path + ("?" + query if query else "") + "#catalogue-results"


class CatalogueBrowseView(ListView):
    template_name = "store/catalogue.html"
    context_object_name = "products"
    category = None

    def get_paginate_by(self, queryset):
        return settings.STOREFRONT_PRODUCTS_PER_PAGE

    def paginate_queryset(self, queryset, page_size):
        # Keep useful results for malformed/outdated page numbers, preserving filters.
        paginator = self.get_paginator(queryset, page_size, allow_empty_first_page=True)
        page = paginator.get_page(self.request.GET.get("page", 1))
        return paginator, page, page.object_list, page.has_other_pages()

    def get_queryset(self):
        base = Product.objects.browsable()
        if self.category:
            descendants = Category.objects.browsable().filter(path__startswith=self.category.path)
            base = base.filter(categories__in=descendants).distinct()
        # Only publish filter values backed by visible products/children.
        colour_values = AttributeValue.objects.filter(attribute__code__in=("colour", "color"), product__is_public=True).filter(Q(product__structure=Product.STANDALONE) | Q(product__structure=Product.CHILD, product__parent__is_public=True))
        if self.category:
            colour_values = colour_values.filter(Q(product__categories__in=descendants) | Q(product__parent__categories__in=descendants))
        colours = sorted({value for value in colour_values.values_list("value_text", flat=True) if value})
        data = self.request.GET.copy()
        if not data.get("sort"):
            data["sort"] = "featured"
        self.filter_form = BrowseForm(data, colours=colours)
        self.valid_filters = self.filter_form.is_valid()
        if not self.valid_filters:
            return base.none()
        filters = self.filter_form.cleaned_data
        first_record = Stock.objects.filter(product_id=OuterRef("product_id")).order_by("pk").values("pk")[:1]
        stock = Stock.objects.filter(pk=Subquery(first_record), product__is_public=True, price__isnull=False, price_currency=settings.OSCAR_DEFAULT_CURRENCY).filter(Q(product_id=OuterRef("pk"), product__structure=Product.STANDALONE) | Q(product__parent_id=OuterRef("pk"), product__structure=Product.CHILD, product__parent__is_public=True))
        stock = stock.annotate(net_available=Coalesce(F("num_in_stock"), 0) - Coalesce(F("num_allocated"), 0))
        available = Q(net_available__gt=0) | Q(product__product_class__track_stock=False) | Q(product__parent__product_class__track_stock=False)
        if filters["in_stock"]:
            stock = stock.filter(available)
        if filters["colour"]:
            stock = stock.filter(product__attribute_values__attribute__code__in=("colour", "color"), product__attribute_values__value_text__in=filters["colour"])
        for name, lookup in (("min_price", "price__gte"), ("max_price", "price__lte")):
            if filters[name] is not None:
                stock = stock.filter(**{lookup: filters[name]})
        if filters["q"]:
            term = filters["q"]
            stock = stock.filter(Q(partner_sku__icontains=term) | Q(product__title__icontains=term) | Q(product__upc__icontains=term) | Q(product__description__icontains=term) | Q(product__parent__title__icontains=term) | Q(product__parent__upc__icontains=term) | Q(product__parent__description__icontains=term) | Q(product__attribute_values__attribute__code__in=("colour", "color"), product__attribute_values__value_text__icontains=term))
        stock = stock.annotate(availability_rank=Case(When(available, then=Value(0)), default=Value(1), output_field=IntegerField())).order_by("availability_rank", "price", "pk")
        queryset = base.annotate(browse_stock_id=Subquery(stock.values("pk")[:1]), browse_price=Subquery(stock.values("price")[:1], output_field=DecimalField(max_digits=12, decimal_places=2)))
        self.has_constraints = bool(filters["q"] or filters["colour"] or filters["in_stock"] or filters["min_price"] is not None or filters["max_price"] is not None)
        if self.has_constraints:
            queryset = queryset.filter(browse_stock_id__isnull=False)
        ordering = {
            "featured": ("-priority", "pk"),
            "price-asc": (F("browse_price").asc(nulls_last=True), "pk"),
            "price-desc": (F("browse_price").desc(nulls_last=True), "pk"),
            "newest": ("-date_created", "-pk"),
            "title": ("title", "pk"),
        }
        return queryset.select_related("product_class").prefetch_related("images", "stockrecords", "categories").order_by(*ordering[filters["sort"]])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        products = list(context["products"])
        records = {record.pk: record for record in Stock.objects.filter(pk__in=[getattr(product, "browse_stock_id", None) for product in products]).select_related("product__product_class", "product__parent__product_class").prefetch_related("product__images", "product__parent__images")}
        for product in products:
            record = records.get(getattr(product, "browse_stock_id", None))
            if record:
                purchase = self.request.strategy.fetch_for_product(record.product, stockrecord=record)
                product._browse_purchase = purchase
                if self.has_constraints and product.is_parent:
                    product.browse_variant = record.product
                    product.browse_variant._browse_purchase = purchase
        context["products"] = products
        form = self.filter_form
        active = []
        if self.valid_filters:
            filters = form.cleaned_data
            for colour in filters["colour"]:
                active.append({"label": colour, "url": query_url(self.request, colour=[value for value in filters["colour"] if value != colour])})
            for key, label in (("min_price", "Min"), ("max_price", "Max")):
                if filters[key] is not None:
                    active.append({"label": f"{label} {filters[key]:.2f} {settings.OSCAR_DEFAULT_CURRENCY}", "url": query_url(self.request, **{key: None})})
            if filters["in_stock"]:
                active.append({"label": "In stock", "url": query_url(self.request, in_stock=None)})
            if filters["q"]:
                active.append({"label": f'Search: {filters["q"]}', "url": query_url(self.request, q=None)})
        categories = Category.objects.browsable().order_by("path")
        context.update({"filter_form": form, "category": self.category, "browse_categories": categories, "active_filters": active, "currency": settings.OSCAR_DEFAULT_CURRENCY, "clear_filters_url": self.request.path, "browse_title": self.category.name if self.category else "Find your everyday.", "all_products_url": reverse("catalogue:index")})
        return context


class CategoryBrowseView(CatalogueBrowseView):
    def get(self, request, *args, **kwargs):
        self.category = get_object_or_404(Category.objects.browsable(), pk=kwargs["pk"])
        expected = self.category.get_absolute_url()
        if unquote(request.path) != unquote(expected):
            query = request.GET.urlencode()
            return HttpResponsePermanentRedirect(expected + ("?" + query if query else ""))
        return super().get(request, *args, **kwargs)
