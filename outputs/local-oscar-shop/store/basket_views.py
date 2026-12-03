from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.loader import render_to_string
from django.urls import reverse
from extra_views import ModelFormSetView
from oscar.apps.basket.views import BasketAddView, BasketView, Applicator
from oscar.core.loading import get_model
from oscar.core.utils import is_ajax
from oscar.core import ajax
from store.cart_forms import StoreCartFormSet, CartLineForm


class PublicBasketAddView(BasketAddView):
    """Keep Oscar's SKU validation and reject unpublished direct SKU requests."""

    def post(self, request, *args, **kwargs):
        product = get_object_or_404(self.product_model.objects.select_related("parent"), pk=kwargs["pk"])
        if not product.is_public or (product.is_child and not product.parent.is_public):
            raise Http404()
        return super().post(request, *args, **kwargs)


class StoreCartView(BasketView):
    formset_class = StoreCartFormSet
    form_class = CartLineForm

    def remove_deleted_forms(self, formset):
        # Oscar reindexes the remaining forms; Django's cached deletion indexes
        # must be rebuilt for that new list before a second validation pass.
        formset.__dict__.pop("_deleted_form_indexes", None)
        return super().remove_deleted_forms(formset)

    def formset_invalid(self, formset):
        if getattr(formset, "ownership_error", False):
            if is_ajax(self.request):
                messages = ajax.FlashMessages()
                messages.warning("Your basket changed. Refresh the saved basket before updating.")
                return self.json_response(self.get_context_data(formset=formset), messages)
            return ModelFormSetView.formset_invalid(self, formset)
        return super().formset_invalid(formset)

    def get_context_data(self, **kwargs):
        # ModelForm validation can mutate its in-memory Line even if saving is
        # rejected. Always price and render persisted lines, retaining bound
        # fields separately so the customer's rejected input remains editable.
        basket = self.request.basket
        if basket.pk:
            basket = self.basket_model.objects.get(pk=basket.pk)
            basket.strategy = self.request.strategy
            self.request.basket = basket
        lines = list(basket.all_lines())
        prices_known = all(line.purchase_info.price.exists and line.purchase_info.price.currency == basket.currency for line in lines)
        if prices_known:
            Applicator().apply(basket, self.request.user, self.request)
            context = super().get_context_data(**kwargs)
        else:
            context = ModelFormSetView.get_context_data(self, **kwargs)
            context["voucher_form"] = self.get_basket_voucher_form()
            context["basket_warnings"] = []
        context["basket"] = basket
        formset = context["formset"]
        persisted = {line.pk: line for line in lines}
        rows = []
        issues = []
        for form in formset:
            line = persisted.get(form.instance.pk)
            if line is None:
                continue
            purchase = line.purchase_info
            priced = purchase.price.exists and purchase.price.currency == basket.currency
            available, reason = purchase.availability.is_purchase_permitted(line.quantity)
            public = line.product.is_public and (not line.product.is_child or line.product.parent.is_public)
            issue = reason if not available else ""
            if not public:
                issue = "This item is no longer available. Remove it to continue."
            if not priced:
                issue = "A current price is unavailable. Remove this item to continue."
            if issue:
                issues.append(issue)
            options = [{"name": value.attribute.name, "value": value.value_as_text} for value in line.product.get_attribute_values() if value.attribute.code in ("colour", "color", "size", "finish") and value.value_as_text]
            rows.append({"form": form, "line": line, "purchase": purchase, "priced": priced, "issue": issue, "options": options, "warning": line.get_warning() if priced else ""})
        errors = bool(formset.is_bound and formset.total_error_count())
        context.update({"cart_rows": rows, "cart_prices_known": prices_known, "cart_has_errors": errors, "cart_has_issues": bool(issues), "can_checkout": bool(lines) and prices_known and not issues and not errors})
        return context

    def formset_valid(self, formset):
        response = super().formset_valid(formset)
        if self.request.POST.get("checkout") and not is_ajax(self.request):
            return redirect("checkout:index")
        return response

    def json_response(self, ctx, flash_messages):
        payload = {
            "content_html": render_to_string("oscar/basket/partials/basket_content.html", ctx, request=self.request),
            "messages": flash_messages.as_dict(),
            "cart_valid": not ctx["cart_has_errors"],
        }
        if self.request.POST.get("checkout") and ctx["can_checkout"]:
            payload["checkout_url"] = reverse("checkout:index")
        return JsonResponse(payload)
