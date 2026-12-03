"""Local PayPal sandbox integration; independent data and local-only browser UI."""
from django.core.exceptions import ImproperlyConfigured
import re
import os
from .settings_production import *

if PRODUCTION_REHEARSAL or PAYPAL_ENVIRONMENT != "sandbox":
    raise ImproperlyConfigured("PayPal staging requires sandbox and PRODUCTION_REHEARSAL=0.")
if DATABASES["default"]["NAME"] != "dayform_stage" and not re.fullmatch(r"dayform_stage_qa_[a-f0-9]{8}", DATABASES["default"]["NAME"]):
    raise ImproperlyConfigured("Staging must use its own dedicated database.")
STOREFRONT_PAYPAL_STAGING = True
STOREFRONT_REQUIRE_PAYPAL = True
STOREFRONT_BRAND = OSCAR_SHOP_NAME = "DAYFORM SANDBOX"
OSCAR_DEFAULT_CURRENCY = "USD"
# Test shipping/taxes are allowed; only the no-payment checkout is blocked.
STOREFRONT_CHECKOUT_MODE = "demo"
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
# Browser UI is bound exclusively to loopback and supports PayPal's local
# browser return URL without installing a new root CA in the user's computer.
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = False
SESSION_COOKIE_NAME = "dayform_stage_session"
CSRF_COOKIE_NAME = "dayform_stage_csrf"
SECURE_HSTS_SECONDS = 0
CSRF_TRUSTED_ORIGINS = ["http://127.0.0.1:8003", "http://localhost:8003", "https://localhost:8444"]
PAYPAL_BASE_URL = STOREFRONT_EMAIL_BASE_URL = "http://127.0.0.1:8003"
STOREFRONT_EMAIL_MODE = "local"
POST_OFFICE = {**POST_OFFICE, "BACKENDS": {"local": "django.core.mail.backends.filebased.EmailBackend"}}
EMAIL_FILE_PATH = DATA_DIR / "emails"
EMAIL_FILE_PATH.mkdir(exist_ok=True)
EASYPOST_API_KEY = ""
if os.environ.get("STAGING_READONLY_QA_UI") == "1":
    STOREFRONT_BRAND = OSCAR_SHOP_NAME = "DAYFORM OFFLINE QA (read-only)"
    STOREFRONT_OFFLINE_QA = True
    PAYPAL_CLIENT_ID = PAYPAL_CLIENT_SECRET = PAYPAL_WEBHOOK_ID = PAYPAL_MERCHANT_ID = ""
    PAYPAL_BASE_URL = STOREFRONT_EMAIL_BASE_URL = "http://127.0.0.1:8004"
    SESSION_COOKIE_NAME = "dayform_qa_session"
    CSRF_COOKIE_NAME = "dayform_qa_csrf"
    CSRF_TRUSTED_ORIGINS = ["http://127.0.0.1:8004", "http://localhost:8004"]
    MIDDLEWARE = ["store.staging_gateway.ReadOnlyQAMiddleware", *MIDDLEWARE]
