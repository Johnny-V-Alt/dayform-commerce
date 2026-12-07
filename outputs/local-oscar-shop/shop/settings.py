"""Local development settings. Oscar supplies the storefront and dashboard."""
import os
import secrets
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv

from oscar.defaults import *  # noqa: F403

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("STOREFRONT_DATA_DIR", BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
load_dotenv(DATA_DIR / "paypal.env", override=False)
load_dotenv(DATA_DIR / "logistics.env", override=False)
load_dotenv(DATA_DIR / "email.env", override=False)
load_dotenv(DATA_DIR / "product-agents.env", override=False)
load_dotenv(DATA_DIR / "aftercare.env", override=False)
AFTERCARE = {
    'structured_decisions': os.environ.get('AFTERCARE_STRUCTURED_DECISIONS','0') == '1',
    'local_fixture': os.environ.get('AFTERCARE_LOCAL_FIXTURE', '0') == '1',
    'enabled': os.environ.get('AFTERCARE_ENABLED', '0') == '1',
    'base_url': os.environ.get('AFTERCARE_BASE_URL', ''),
    'model': os.environ.get('AFTERCARE_MODEL', ''),
    'api_key': os.environ.get('AFTERCARE_API_KEY', ''),
    'input_price': os.environ.get('AFTERCARE_INPUT_PRICE', '0'),
    'output_price': os.environ.get('AFTERCARE_OUTPUT_PRICE', '0'),
    'budget': os.environ.get('AFTERCARE_TASK_BUDGET', '0.10'),
    'strategy': os.environ.get('AFTERCARE_SEARCH', 'keyword'),
    'embedding_url': os.environ.get('AFTERCARE_EMBEDDING_URL', ''),
    'embedding_key': os.environ.get('AFTERCARE_EMBEDDING_KEY', ''),
    'embedding_model': os.environ.get('AFTERCARE_EMBEDDING_MODEL', ''),
    'embedding_input_price': os.environ.get('AFTERCARE_EMBEDDING_INPUT_PRICE', '0.02'),
    'dimensions': int(os.environ.get('AFTERCARE_EMBEDDING_DIMENSIONS', '1536')),
    'rerank': os.environ.get('AFTERCARE_RERANK', '0') == '1',
    'rerank_url': os.environ.get('AFTERCARE_RERANK_URL', ''),
    'rerank_key': os.environ.get('AFTERCARE_RERANK_KEY', ''),
    'rerank_model': os.environ.get('AFTERCARE_RERANK_MODEL', ''),
    'rerank_request_price': os.environ.get('AFTERCARE_RERANK_REQUEST_PRICE', '0.001'),
}
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if os.environ.get("DJANGO_SETTINGS_MODULE") == "shop.settings_production":
        from django.core.exceptions import ImproperlyConfigured
        raise ImproperlyConfigured("Production requires DJANGO_SECRET_KEY.")
    secret_file = DATA_DIR / "secret-key.txt"
    if not secret_file.exists():
        secret_file.write_text(secrets.token_urlsafe(50), encoding="utf-8")
    SECRET_KEY = secret_file.read_text(encoding="utf-8").strip()
DEBUG = True
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "testserver"]
INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages",
    "django.contrib.staticfiles", "django.contrib.sites", "django.contrib.flatpages",
    "oscar.config.Shop",
    "oscar.apps.analytics.apps.AnalyticsConfig",
    "store.checkout_config.StoreCheckoutConfig",
    "oscar.apps.address.apps.AddressConfig",
    "oscar.apps.shipping.apps.ShippingConfig",
    "store.catalogue_config.StoreCatalogueConfig",
    "oscar.apps.catalogue.reviews.apps.CatalogueReviewsConfig",
    "oscar.apps.communication.apps.CommunicationConfig",
    "oscar.apps.partner.apps.PartnerConfig",
    "store.basket_config.StoreBasketConfig",
    "oscar.apps.payment.apps.PaymentConfig",
    "oscar.apps.offer.apps.OfferConfig",
    "oscar.apps.order.apps.OrderConfig",
    "oscar.apps.customer.apps.CustomerConfig",
    "store.catalogue_config.StoreSearchConfig",
    "oscar.apps.voucher.apps.VoucherConfig",
    "oscar.apps.wishlists.apps.WishlistsConfig",
    "oscar.apps.dashboard.apps.DashboardConfig",
    "oscar.apps.dashboard.reports.apps.ReportsDashboardConfig",
    "oscar.apps.dashboard.users.apps.UsersDashboardConfig",
    "oscar.apps.dashboard.orders.apps.OrdersDashboardConfig",
    "oscar.apps.dashboard.catalogue.apps.CatalogueDashboardConfig",
    "oscar.apps.dashboard.offers.apps.OffersDashboardConfig",
    "oscar.apps.dashboard.partners.apps.PartnersDashboardConfig",
    "oscar.apps.dashboard.pages.apps.PagesDashboardConfig",
    "oscar.apps.dashboard.ranges.apps.RangesDashboardConfig",
    "oscar.apps.dashboard.reviews.apps.ReviewsDashboardConfig",
    "oscar.apps.dashboard.vouchers.apps.VouchersDashboardConfig",
    "oscar.apps.dashboard.communications.apps.CommunicationsDashboardConfig",
    "oscar.apps.dashboard.shipping.apps.ShippingDashboardConfig",
    "widget_tweaks", "haystack", "treebeard", "sorl.thumbnail", "django_tables2",
    "post_office", "store",
]
SITE_ID = 1
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "store.middleware.StorefrontLocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "oscar.apps.basket.middleware.BasketMiddleware",
    "django.contrib.flatpages.middleware.FlatpageFallbackMiddleware",
]
ROOT_URLCONF = "shop.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"], "APP_DIRS": False,
    "OPTIONS": {"loaders": [
        "django.template.loaders.filesystem.Loader",
        "django.template.loaders.app_directories.Loader",
    ], "context_processors": [
        "django.template.context_processors.debug",
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "django.template.context_processors.i18n",
        "django.template.context_processors.media",
        "oscar.apps.search.context_processors.search_form",
        "oscar.apps.checkout.context_processors.checkout",
        "oscar.apps.communication.notifications.context_processors.notifications",
        "oscar.core.context_processors.metadata",
        "store.context_processors.storefront",
    ]},
}]
WSGI_APPLICATION = "shop.wsgi.application"
DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3", "NAME": DATA_DIR / "db.sqlite3",
    "ATOMIC_REQUESTS": True, "OPTIONS": {"timeout": 20},
}}
AUTHENTICATION_BACKENDS = [
    "oscar.apps.customer.auth_backends.EmailBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]
LANGUAGE_CODE = "en-gb"
LANGUAGES = [("en-gb", "English"), ("zh-hans", "简体中文")]
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "/media/"
MEDIA_ROOT = DATA_DIR / "media"
# WebP supports transparent uploads without the Pillow 13 JPEG/RGBA failure.
THUMBNAIL_FORMAT = "WEBP"
EMAIL_BACKEND = "store.email_backend.QueuedEmailBackend"
EMAIL_FILE_PATH = DATA_DIR / "emails"
STOREFRONT_EMAIL_MODE = os.environ.get("STOREFRONT_EMAIL_MODE", "local")
STOREFRONT_EMAIL_BASE_URL = os.environ.get("STOREFRONT_EMAIL_BASE_URL", "http://127.0.0.1:8001").rstrip("/")
DEFAULT_FROM_EMAIL = os.environ.get("STOREFRONT_FROM_EMAIL", "DAYFORM <demo@example.test>")
OSCAR_FROM_EMAIL = DEFAULT_FROM_EMAIL
OSCAR_SAVE_SENT_EMAILS_TO_DB = False  # Queue acceptance is not confirmed delivery.
EMAIL_HOST = os.environ.get("STOREFRONT_SMTP_HOST", "")
EMAIL_PORT = int(os.environ.get("STOREFRONT_SMTP_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("STOREFRONT_SMTP_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("STOREFRONT_SMTP_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("STOREFRONT_SMTP_TLS", "1") == "1"
EMAIL_USE_SSL = os.environ.get("STOREFRONT_SMTP_SSL", "0") == "1"
EMAIL_TIMEOUT = 10
POST_OFFICE = {
    "BACKENDS": {"local": "store.email_backend.LocalCaptureBackend", "smtp": "store.email_backend.ConfiguredSMTPBackend"},
    "DEFAULT_MAILER": "local", "DEFAULT_PRIORITY": "medium",
    "THREADS_PER_PROCESS": 1, "BATCH_SIZE": 25, "BATCH_DELIVERY_TIMEOUT": 45,
    "MAX_RETRIES": 4, "RETRY_INTERVAL": timedelta(seconds=15),
    "LOG_LEVEL": 2, "MESSAGE_ID_ENABLED": True,
    "MESSAGE_ID_FQDN": "dayform.local", "CELERY_ENABLED": False,
}
HAYSTACK_CONNECTIONS = {"default": {
    "ENGINE": "haystack.backends.whoosh_backend.WhooshEngine",
    "PATH": str(DATA_DIR / "search-index"),
}}
STOREFRONT_BRAND = "DAYFORM"
STOREFRONT_PRODUCTS_PER_PAGE = 4
OSCAR_SHOP_NAME = STOREFRONT_BRAND
OSCAR_SHOP_TAGLINE = "Everyday, considered."
OSCAR_DEFAULT_CURRENCY = "CNY"
OSCAR_ALLOW_ANON_CHECKOUT = True
OSCAR_SEARCH_FACETS = {"fields": {}, "queries": {}}
OSCAR_INITIAL_ORDER_STATUS = "Pending"
OSCAR_INITIAL_LINE_STATUS = "Pending"
OSCAR_ORDER_STATUS_PIPELINE = {
    "Awaiting payment": ("Pending", "Cancelled", "Payment review"),
    "Payment review": ("Cancelled",),
    "Pending": ("Being processed", "Partially shipped", "Shipped", "Cancelled"),
    "Being processed": ("Partially shipped", "Shipped", "Complete", "Cancelled"),
    "Partially shipped": ("Shipped", "Closed"),
    "Shipped": ("Complete", "Closed"),
    "Closed": (),
    "Complete": (), "Cancelled": (),
}
OSCAR_ORDER_STATUS_CASCADE = {
    "Being processed": "Being processed", "Shipped": "Shipped", "Complete": "Shipped", "Cancelled": "Cancelled",
}
OSCAR_LINE_STATUS_PIPELINE = {
    "Pending": ("Being processed", "Partially shipped", "Shipped", "Cancelled"),
    "Being processed": ("Partially shipped", "Shipped", "Cancelled"),
    "Partially shipped": ("Shipped", "Cancelled"),
    "Shipped": (), "Cancelled": (),
}
LOGIN_REDIRECT_URL = "/"
STOREFRONT_CHECKOUT_MODE = os.environ.get("STOREFRONT_CHECKOUT_MODE", "demo")
OSCAR_DYNAMIC_CLASS_LOADER = "store.loading.checkout_class_loader"
from store.dashboard_access import checkout_settings_access, payments_access
OSCAR_DASHBOARD_NAVIGATION = [*OSCAR_DASHBOARD_NAVIGATION, {
    "label": "Delivery & tax", "icon": "fas fa-truck",
    "url_name": "checkout-settings", "access_fn": checkout_settings_access,
}]
PAYPAL_ENVIRONMENT = os.environ.get("PAYPAL_ENVIRONMENT", "sandbox")
PAYPAL_CLIENT_ID = os.environ.get("PAYPAL_CLIENT_ID", "")
PAYPAL_CLIENT_SECRET = os.environ.get("PAYPAL_CLIENT_SECRET", "")
PAYPAL_WEBHOOK_ID = os.environ.get("PAYPAL_WEBHOOK_ID", "")
PAYPAL_MERCHANT_ID = os.environ.get("PAYPAL_MERCHANT_ID", "")
PAYPAL_BASE_URL = os.environ.get("PAYPAL_BASE_URL", "http://127.0.0.1:8001").rstrip("/")
PAYPAL_ORDER_LIFETIME_MINUTES = 30
OSCAR_DASHBOARD_NAVIGATION += [{"label": "PayPal payments", "icon": "fas fa-credit-card", "url_name": "paypal-dashboard", "access_fn": payments_access}]
EASYPOST_API_KEY = os.environ.get("EASYPOST_API_KEY", "")
from store.dashboard_access import fulfilment_access
OSCAR_DASHBOARD_NAVIGATION += [{"label": "Fulfilment & returns", "icon": "fas fa-box", "url_name": "fulfilment-dashboard", "access_fn": fulfilment_access}]
from store.dashboard_access import notifications_access
OSCAR_DASHBOARD_NAVIGATION += [{"label": "Email notifications", "icon": "fas fa-envelope", "url_name": "email-dashboard", "access_fn": notifications_access}]

# Optional feature: model credentials stay server-side, outside Git.
PRODUCT_AGENT_CONFIG = {
    "enabled": os.environ.get("PRODUCT_AGENTS_ENABLED", "0") == "1",
    "base_url": os.environ.get("PRODUCT_AGENTS_BASE_URL", ""),
    "agents": {stage: {
        "model": os.environ.get("PRODUCT_AGENT_" + stage.upper() + "_MODEL", ""),
        "api_key": os.environ.get("PRODUCT_AGENT_" + stage.upper() + "_KEY", ""),
        "input_usd_per_million": os.environ.get("PRODUCT_AGENT_" + stage.upper() + "_INPUT_PRICE"),
        "output_usd_per_million": os.environ.get("PRODUCT_AGENT_" + stage.upper() + "_OUTPUT_PRICE"),
    } for stage in ("facts", "writer", "checker")},
}
from store.dashboard_access import product_agents_access
OSCAR_DASHBOARD_NAVIGATION += [{"label": "AI product assistant", "icon": "fas fa-robot", "url_name": "product-agents", "access_fn": product_agents_access}]
