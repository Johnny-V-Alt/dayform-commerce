from decimal import Decimal

from django import forms
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import permission_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from oscar.core.loading import get_model

from store.models import DeliveryService, TaxRule


class DeliveryForm(forms.Form):
    name = forms.CharField(max_length=128)
    description = forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), required=False)
    countries = forms.ModelMultipleChoiceField(queryset=None, help_text="Destinations offered by this service.")
    currency = forms.RegexField(regex=r"^[A-Z]{3}$", initial="CNY", max_length=3)
    pricing = forms.ChoiceField(choices=[("charges", "Oscar order / item charges"), ("weight", "Oscar weight bands")])
    price_per_order = forms.DecimalField(min_value=0, max_digits=12, decimal_places=2, initial=0, required=False)
    price_per_item = forms.DecimalField(min_value=0, max_digits=12, decimal_places=2, initial=0, required=False)
    free_shipping_threshold = forms.DecimalField(min_value=0, max_digits=12, decimal_places=2, required=False, help_text="Discounted goods before tax. Leave blank for no threshold.")
    weight_method = forms.ModelChoiceField(queryset=None, required=False, help_text="Create the method and positive weight bands in Oscar's shipping dashboard first.")
    minimum_days = forms.IntegerField(min_value=0, initial=5)
    maximum_days = forms.IntegerField(min_value=0, initial=10)
    excluded_regions = forms.CharField(required=False, help_text="Comma-separated country-region codes, e.g. US-HI, US-AK.")
    active = forms.BooleanField(required=False, initial=True)
    is_demo = forms.BooleanField(required=False, initial=True, label="Test configuration (demo mode only)")

    def __init__(self, *args, instance=None, **kwargs):
        self.instance = instance
        super().__init__(*args, **kwargs)
        self.fields["countries"].queryset = get_model("address", "Country").objects.all()
        self.fields["weight_method"].queryset = get_model("shipping", "WeightBased").objects.all()
        if instance and not self.is_bound:
            method = instance.method
            self.initial.update({"name": method.name, "description": method.description, "countries": list(method.countries.values_list("pk", flat=True)), "pricing": "charges" if instance.charges_id else "weight", "currency": instance.currency, "weight_method": instance.weight_method_id, "minimum_days": instance.minimum_days, "maximum_days": instance.maximum_days, "excluded_regions": ", ".join(instance.excluded_regions), "active": instance.active, "is_demo": instance.is_demo})
            if instance.charges_id:
                self.initial.update({key: getattr(method, key) for key in ("price_per_order", "price_per_item", "free_shipping_threshold")})
        for field in self.fields.values():
            if not isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-control"

    def clean(self):
        data = super().clean()
        if data.get("minimum_days", 0) > data.get("maximum_days", 0):
            self.add_error("maximum_days", "Maximum days must be at least the minimum.")
        if data.get("pricing") == "weight" and not data.get("weight_method"):
            self.add_error("weight_method", "Choose an Oscar weight-based method.")
        if data.get("pricing") == "charges":
            for name in ("price_per_order", "price_per_item"):
                if data.get(name) is None:
                    self.add_error(name, "Enter an amount, including zero if appropriate.")
        regions = [value.strip().upper() for value in data.get("excluded_regions", "").split(",") if value.strip()]
        import re
        if any(not re.fullmatch(r"[A-Z]{2}-[A-Z0-9]{1,8}", value) for value in regions):
            self.add_error("excluded_regions", "Use country-region codes such as US-HI.")
        data["excluded_regions"] = regions
        if data.get("name"):
            existing = get_model("shipping", "OrderAndItemCharges").objects.filter(name=data["name"])
            if self.instance and self.instance.charges_id:
                existing = existing.exclude(pk=self.instance.charges_id)
            if data.get("pricing") == "charges" and existing.exists():
                self.add_error("name", "This delivery name is already used.")
        if data.get("weight_method"):
            used = DeliveryService.objects.filter(weight_method=data["weight_method"])
            if self.instance:
                used = used.exclude(pk=self.instance.pk)
            if used.exists():
                self.add_error("weight_method", "That method is already linked to a service.")
            names = get_model("shipping", "WeightBased").objects.filter(name=data.get("name", "")).exclude(pk=data["weight_method"].pk)
            if names.exists():
                self.add_error("name", "This weight method name is already used.")
        return data

    @transaction.atomic
    def save(self):
        data = self.cleaned_data
        service = self.instance or DeliveryService()
        if data["pricing"] == "charges":
            method = service.charges if service.charges_id else get_model("shipping", "OrderAndItemCharges")()
            for name in ("name", "description", "price_per_order", "price_per_item", "free_shipping_threshold"):
                setattr(method, name, data[name])
            method.save()
            service.charges, service.weight_method = method, None
        else:
            method = data["weight_method"]
            method.name, method.description = data["name"], data["description"]
            method.save()
            service.weight_method, service.charges = method, None
        method.countries.set(data["countries"])
        for name in ("currency", "minimum_days", "maximum_days", "excluded_regions", "active", "is_demo"):
            setattr(service, name, data[name])
        service.full_clean()
        service.save()
        return service


class TaxRuleForm(forms.ModelForm):
    class Meta:
        model = TaxRule
        fields = ["name", "country", "region", "category", "currency", "rate", "active", "is_demo"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if not isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-control"


class DestinationForm(forms.Form):
    countries = forms.ModelMultipleChoiceField(queryset=None, required=False, label="Enabled destination countries", help_text="A matching delivery service and tax rule are also required. Disabling a destination does not alter saved orders.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        countries = get_model("address", "Country").objects.all()
        self.fields["countries"].queryset = countries
        self.fields["countries"].widget.attrs["class"] = "form-control"
        if not self.is_bound:
            self.initial["countries"] = list(countries.filter(is_shipping_country=True).values_list("pk", flat=True))


@staff_member_required(login_url="dashboard:login")
@permission_required("store.change_deliveryservice", raise_exception=True)
def destinations_edit(request):
    form = DestinationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            countries = get_model("address", "Country").objects.all()
            countries.exclude(pk__in=form.cleaned_data["countries"]).update(is_shipping_country=False)
            countries.filter(pk__in=form.cleaned_data["countries"]).update(is_shipping_country=True)
        messages.success(request, "Destination countries saved. Existing orders remain unchanged.")
        return redirect("checkout-settings")
    return render(request, "store/checkout/settings_form.html", {"form": form, "page_title": "Manage destination countries"})


@staff_member_required(login_url="dashboard:login")
@permission_required("store.view_deliveryservice", raise_exception=True)
def settings_view(request):
    return render(request, "store/checkout/settings.html", {"services": DeliveryService.objects.select_related("charges", "weight_method"), "tax_rules": TaxRule.objects.select_related("country")})


@staff_member_required(login_url="dashboard:login")
@permission_required("store.change_deliveryservice", raise_exception=True)
def delivery_edit(request, pk=None):
    instance = get_object_or_404(DeliveryService, pk=pk) if pk else None
    form = DeliveryForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Delivery configuration saved. Existing orders keep their captured charges.")
        return redirect("checkout-settings")
    return render(request, "store/checkout/settings_form.html", {"form": form, "page_title": "Edit delivery service" if instance else "Add delivery service"})


@staff_member_required(login_url="dashboard:login")
@permission_required("store.change_taxrule", raise_exception=True)
def tax_edit(request, pk=None):
    instance = get_object_or_404(TaxRule, pk=pk) if pk else None
    form = TaxRuleForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Tax configuration saved. Quotes are recalculated before confirmation.")
        return redirect("checkout-settings")
    return render(request, "store/checkout/settings_form.html", {"form": form, "page_title": "Edit tax rule" if instance else "Add tax rule"})
