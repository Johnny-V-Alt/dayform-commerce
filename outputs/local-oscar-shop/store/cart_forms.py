from django import forms
from django.forms import modelformset_factory
from oscar.apps.basket.forms import BasketLineForm
from oscar.apps.basket.formsets import BaseBasketLineFormSet
from oscar.core.loading import get_model


class CartLineForm(BasketLineForm):
    quantity = forms.IntegerField(label="Quantity", required=True, min_value=0)

    def clean_quantity(self):
        # Give a precise SKU-level stock message before Oscar's aggregate
        # basket check, which also covers the less common multi-line case.
        if self.cleaned_data["quantity"] > 0:
            self.check_permission(self.cleaned_data["quantity"])
        quantity = super().clean_quantity()
        if quantity:
            product = self.instance.product
            if not product.is_public or (product.is_child and not product.parent.is_public):
                raise forms.ValidationError("This item is no longer available. Remove it to continue.")
            price = self.instance.purchase_info.price
            if not price.exists or price.currency != self.instance.basket.currency:
                raise forms.ValidationError("A current price is unavailable. Remove this item and add it again when available.")
        return quantity


class CartLineFormSet(BaseBasketLineFormSet):
    def clean(self):
        self.ownership_error = False
        allowed_ids = set(self.queryset.values_list("pk", flat=True))
        for form in self.forms:
            raw_id = form.data.get(form.add_prefix("id"))
            try:
                line_id = int(raw_id)
            except (ValueError, TypeError):
                self.ownership_error = True
                raise forms.ValidationError("Your basket changed. Refresh the saved basket before updating.")
            if line_id not in allowed_ids:
                self.ownership_error = True
                raise forms.ValidationError("Your basket changed. Refresh the saved basket before updating.")
        super().clean()


StoreCartFormSet = modelformset_factory(get_model("basket", "Line"), form=CartLineForm, formset=CartLineFormSet, extra=0, can_delete=True)
