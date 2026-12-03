import uuid
from django import forms
from store.models import FulfilmentShipment


class QuantityForm(forms.Form):
    request_id = forms.UUIDField(widget=forms.HiddenInput, initial=uuid.uuid4)

    def __init__(self, *args, rows, mode="dispatch", **kwargs):
        super().__init__(*args, **kwargs)
        self.item_fields = []
        for row in rows:
            line = row["line"]
            available = row["to_ship"] if mode == "dispatch" else row["return_available"]
            name = f"qty_{line.pk}"
            self.fields[name] = forms.IntegerField(min_value=0, max_value=line.quantity, initial=0, label=f"{line.title} · {line.partner_sku}", widget=forms.NumberInput(attrs={"max": available, "class": "form-control", "inputmode": "numeric"}))
            self.item_fields.append({"row": row, "quantity": self[name], "available": available})

    def quantities(self):
        return {int(name[4:]): self.cleaned_data[name] for name in self.fields if name.startswith("qty_")}


class DispatchForm(QuantityForm):
    carrier = forms.ChoiceField(choices=FulfilmentShipment.CARRIERS)
    tracking_number = forms.CharField(max_length=100)
    easypost_tracker_id = forms.RegexField(regex=r"^trk_[A-Za-z0-9]{1,60}$", max_length=64, required=False, help_text="Optional existing tracker from your EasyPost account. No label will be purchased.")


class ReturnForm(QuantityForm):
    reason = forms.CharField(max_length=500, widget=forms.Textarea(attrs={"rows": 3, "class": "form-control"}))


class ReceiveForm(forms.Form):
    request_id = forms.UUIDField(widget=forms.HiddenInput, initial=uuid.uuid4)
    note = forms.CharField(max_length=500, required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, rows, **kwargs):
        super().__init__(*args, **kwargs)
        self.item_fields = []
        for row in rows:
            pk = row["line"].pk
            for prefix in ("qty", "restock"):
                self.fields[f"{prefix}_{pk}"] = forms.IntegerField(min_value=0, max_value=row["entry"].quantity, initial=0, widget=forms.NumberInput(attrs={"max": row["remaining"], "class": "form-control", "inputmode": "numeric"}))
            self.item_fields.append({"row": row, "quantity": self[f"qty_{pk}"], "restock": self[f"restock_{pk}"]})

    def quantities(self, prefix):
        return {int(name.split("_")[1]): self.cleaned_data[name] for name in self.fields if name.startswith(prefix + "_")}


class TrackingForm(forms.Form):
    request_id = forms.UUIDField(widget=forms.HiddenInput, initial=uuid.uuid4)
    status = forms.ChoiceField(choices=FulfilmentShipment.STATUSES[1:])
    note = forms.CharField(max_length=500, required=False)


class DecisionForm(forms.Form):
    note = forms.CharField(max_length=500, required=False, widget=forms.Textarea(attrs={"rows": 2}))
    tracking_number = forms.CharField(max_length=100, required=False)
