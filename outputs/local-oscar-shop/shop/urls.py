from django.apps import apps
from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from store.views import HomeView, InformationView
from store import checkout_management
from store import paypal_views
from store import fulfilment_views
from store import notification_views
from store import operations
from store import product_agent_views
from store import aftercare_views

oscar_urls = [
    pattern for pattern in apps.get_app_config("oscar").urls[0]
    if not (getattr(pattern, "name", None) == "home" and str(pattern.pattern) == "")
]

urlpatterns = [
    path('assistant/orders/<str:number>/', aftercare_views.start, name='care-start'),
    path('assistant/guest/<str:number>/<str:verification>/', aftercare_views.start, name='care-guest'),
    path('assistant/sessions/<uuid:pk>/', aftercare_views.detail, name='care-session'),
    path('assistant/sessions/<uuid:pk>/progress/', aftercare_views.progress, name='care-progress'),
    path("dashboard/product-agents/", product_agent_views.dashboard, name="product-agents"),
    path("dashboard/product-agents/<uuid:pk>/", product_agent_views.detail, name="product-agent-detail"),
    path("health/live/", operations.live, name="health-live"),
    path("health/ready/", operations.ready, name="health-ready"),
    path("dashboard/notifications/", notification_views.dashboard, name="email-dashboard"),
    path("dashboard/notifications/<uuid:pk>/", notification_views.detail, name="email-detail"),
    path("dashboard/fulfilment/", fulfilment_views.dashboard, name="fulfilment-dashboard"),
    path("dashboard/fulfilment/orders/<str:number>/", fulfilment_views.order_detail, name="fulfilment-order"),
    path("dashboard/fulfilment/shipments/<uuid:pk>/", fulfilment_views.shipment_detail, name="fulfilment-shipment"),
    path("dashboard/fulfilment/shipments/<uuid:pk>/packing-slip/", fulfilment_views.packing_slip, name="fulfilment-packing-slip"),
    path("dashboard/fulfilment/returns/<uuid:pk>/", fulfilment_views.return_detail, name="fulfilment-return"),
    path("accounts/orders/<str:number>/fulfilment/", fulfilment_views.customer_order, name="customer-fulfilment"),
    path("orders/<str:number>/fulfilment/<str:hash>/", fulfilment_views.customer_order, name="guest-fulfilment"),
    path("payments/paypal/webhook/", paypal_views.webhook, name="paypal-webhook"),
    path("payments/paypal/<uuid:pk>/", paypal_views.payment_detail, name="paypal-payment"),
    path("payments/paypal/<uuid:pk>/return/", paypal_views.payment_return, name="paypal-return"),
    path("payments/paypal/<uuid:pk>/cancel/", paypal_views.payment_cancel, name="paypal-cancel"),
    path("dashboard/payments/paypal/", paypal_views.dashboard, name="paypal-dashboard"),
    path("dashboard/payments/paypal/<uuid:pk>/", paypal_views.dashboard_detail, name="paypal-dashboard-detail"),
    path("", HomeView.as_view(), name="home"),
    path("about/", InformationView.as_view(page="about"), name="store-about"),
    path("faq/", InformationView.as_view(page="faq"), name="store-faq"),
    path("store-information/", InformationView.as_view(page="store-information"), name="store-information"),
    path("i18n/", include("django.conf.urls.i18n")),
    path("dashboard/checkout/", checkout_management.settings_view, name="checkout-settings"),
    path("dashboard/checkout/countries/", checkout_management.destinations_edit, name="checkout-destinations"),
    path("dashboard/checkout/delivery/add/", checkout_management.delivery_edit, name="checkout-delivery-add"),
    path("dashboard/checkout/delivery/<int:pk>/", checkout_management.delivery_edit, name="checkout-delivery-edit"),
    path("dashboard/checkout/tax/add/", checkout_management.tax_edit, name="checkout-tax-add"),
    path("dashboard/checkout/tax/<int:pk>/", checkout_management.tax_edit, name="checkout-tax-edit"),
    path("", include(oscar_urls)),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
