"""Oscar forms with google-i18n-address, also used by Saleor.

The field-mapping approach is adapted from Saleor's account/i18n.py.
See THIRD_PARTY_NOTICES.md for its BSD-3-Clause notice.
"""
import i18naddress
from django import forms
from oscar.apps.checkout.forms import ShippingAddressForm
from oscar.apps.address.forms import UserAddressForm
from oscar.core.loading import get_model


class InternationalAddressMixin:
    I18N_MAPPING = {"country_code": "country", "country_area": "state", "city": "line4", "postal_code": "postcode", "street_address": "line1", "name": "first_name"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        Country = get_model("address", "Country")
        countries = Country.objects.filter(is_shipping_country=True).order_by("printable_name")
        self.fields["country"] = forms.ModelChoiceField(queryset=countries, empty_label="Select a country", label="Country", required=True)
        code = self.data.get(self.add_prefix("country")) if self.is_bound else self.initial.get("country", getattr(self.instance, "country_id", None))
        code = getattr(code, "pk", code)
        self.country_code = code or "US"
        try:
            rules = i18naddress.get_validation_rules({"country_code": self.country_code})
        except ValueError:
            rules = i18naddress.get_validation_rules({})
        self.address_rules = rules
        for rule_field, field_name in self.I18N_MAPPING.items():
            if field_name in self.fields and rule_field not in ("country_code", "name"):
                self.fields[field_name].required = rule_field in rules.required_fields
        labels = {"first_name": "First name", "last_name": "Last name", "line1": "Street address", "line2": "Apartment, suite, etc. (optional)", "line3": "Additional address line (optional)", "line4": "City", "state": "State / province", "postcode": "Postal code", "phone_number": "Phone number (optional)", "notes": "Delivery notes (optional)"}
        for name, label in labels.items():
            self.fields[name].label = label
        if rules.country_area_choices:
            self.fields["state"] = forms.ChoiceField(label=rules.country_area_type.replace("_", " ").title(), choices=[("", "Select a region"), *rules.country_area_choices], required="country_area" in rules.required_fields)
        elif code == "GB":
            self.fields["state"].label = "County (optional)"
        self.fields["postcode"].label = "ZIP code" if rules.postal_code_type == "zip" else "Postal code"
        examples = rules.postal_code_examples[:2]
        self.fields["postcode"].help_text = "For example: " + ", ".join(examples) if examples else "Not required if your destination does not use postal codes."
        autocomplete = {"first_name": "given-name", "last_name": "family-name", "line1": "address-line1", "line2": "address-line2", "line4": "address-level2", "state": "address-level1", "postcode": "postal-code", "country": "country", "phone_number": "tel"}
        for name, field in self.fields.items():
            field.widget.attrs["class"] = "form-control"
            if name in autocomplete:
                field.widget.attrs["autocomplete"] = "shipping " + autocomplete[name]
        # Model validation still runs, but this form has the more complete
        # country rules. Avoid a second, older postcode-regex rejection.
    def _post_clean(self):
        self.instance.POSTCODES_REGEX = {}
        self.instance.POSTCODE_REQUIRED = False
        try:
            super()._post_clean()
        finally:
            # Oscar serializes instance.__dict__ into the checkout session.
            # Validation-only overrides must never become address data.
            self.instance.__dict__.pop("POSTCODES_REGEX", None)
            self.instance.__dict__.pop("POSTCODE_REQUIRED", None)

    def clean(self):
        data = super().clean()
        country = data.get("country")
        if not country:
            return data
        address = {"country_code": country.pk, "country_area": data.get("state", ""), "city": data.get("line4", ""), "postal_code": data.get("postcode", ""), "street_address": "\n".join(data.get(key, "") for key in ("line1", "line2", "line3")), "name": " ".join(data.get(key, "") for key in ("first_name", "last_name"))}
        try:
            normalized = i18naddress.normalize_address(address)
        except i18naddress.InvalidAddressError as error:
            for key, reason in error.errors.items():
                field = self.I18N_MAPPING.get(key)
                if field in self.fields and field not in self.errors:
                    self.add_error(field, "This field is required for this country." if reason == "required" else "This value does not match the selected country or region.")
        else:
            data["state"] = normalized.get("country_area", data.get("state", ""))
            data["postcode"] = normalized.get("postal_code", data.get("postcode", ""))
        return data


class InternationalShippingAddressForm(InternationalAddressMixin, ShippingAddressForm):
    pass


class InternationalUserAddressForm(InternationalAddressMixin, UserAddressForm):
    pass
