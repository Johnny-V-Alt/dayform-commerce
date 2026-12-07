import uuid
from decimal import Decimal
from functools import wraps

from django import forms
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from oscar.core.loading import get_model

from .dashboard_access import product_agents_access
from .models import ProductAgentRun
from .product_agents import AgentPilotError, accounted_cost, configuration, create_run, retry_run, save_review


def staff_only(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            from django.contrib.auth.views import redirect_to_login
            return redirect_to_login(request.get_full_path(), login_url="/dashboard/login/")
        if not product_agents_access(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapped


class NewRunForm(forms.Form):
    product = forms.ModelChoiceField(queryset=get_model("catalogue", "Product").objects.none())
    budget_usd = forms.DecimalField(min_value=Decimal("0.001"), max_value=Decimal("10"), decimal_places=6, initial="0.10", label="Estimated task budget (USD)")
    request_key = forms.UUIDField(widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = get_model("catalogue", "Product").objects.order_by("id")


class ReviewForm(forms.Form):
    title = forms.CharField(max_length=200)
    description = forms.CharField(max_length=10000, widget=forms.Textarea(attrs={"rows": 15, "cols": 75}))
    revision = forms.IntegerField(widget=forms.HiddenInput)
    confirmed = forms.BooleanField(required=False, label="I checked the product facts and accept the edited copy for publication.")


@never_cache
@staff_only
@require_http_methods(["GET", "POST"])
def dashboard(request):
    configured, config_error = True, ""
    try:
        configuration()
    except AgentPilotError as exc:
        configured, config_error = False, str(exc)
    form = NewRunForm(request.POST or None, initial={"request_key": uuid.uuid4()})
    if request.method == "POST":
        if not request.user.has_perm("store.add_productagentrun"):
            raise PermissionDenied
        if form.is_valid():
            try:
                run = create_run(request.user, form.cleaned_data["product"], form.cleaned_data["budget_usd"], form.cleaned_data["request_key"])
                return redirect("product-agent-detail", pk=run.pk)
            except AgentPilotError as exc:
                form.add_error(None, str(exc))
    page = Paginator(ProductAgentRun.objects.filter(owner=request.user).select_related("product"), 20).get_page(request.GET.get("page"))
    return render(request, "store/product_agents/dashboard.html", {"form": form, "page": page, "configured": configured, "config_error": config_error})


@never_cache
@staff_only
@require_http_methods(["GET", "POST"])
def detail(request, pk):
    run = get_object_or_404(ProductAgentRun, pk=pk, owner=request.user)
    form = ReviewForm(initial={**run.draft, "revision": run.revision})
    error = ""
    if request.method == "POST":
        if not request.user.has_perm("store.change_productagentrun"):
            raise PermissionDenied
        action = request.POST.get("action")
        try:
            if action == "retry":
                retry_run(run)
                return redirect("product-agent-detail", pk=run.pk)
            if action not in ("save", "apply"):
                return HttpResponseBadRequest("Unknown action")
            form = ReviewForm(request.POST)
            if form.is_valid():
                if action == "apply" and (not request.user.has_perm("catalogue.change_product") or not form.cleaned_data["confirmed"]):
                    raise PermissionDenied
                save_review(run.pk, request.user, form.cleaned_data["title"], form.cleaned_data["description"], form.cleaned_data["revision"], apply=action == "apply")
                return redirect("product-agent-detail", pk=run.pk)
        except AgentPilotError as exc:
            error = str(exc)
        except ValidationError:
            error = "Product validation failed. Please check the title and description."
    run.refresh_from_db()
    stages = [{"name": name, "done": name in run.steps} for name in ("facts", "writer", "checker")]
    return render(request, "store/product_agents/detail.html", {"run": run, "form": form, "error": error, "stages": stages, "cost": accounted_cost(run), "pending": run.status in ("queued", "running")})
