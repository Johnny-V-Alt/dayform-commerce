"""Isolated local handover demo; external credentials never activate here."""
from .settings import *  # noqa: F403
STOREFRONT_CHECKOUT_MODE = "demo"
STOREFRONT_REQUIRE_PAYPAL = False
STOREFRONT_EMAIL_MODE = "local"
PAYPAL_ENVIRONMENT = "sandbox"
PAYPAL_CLIENT_ID = PAYPAL_CLIENT_SECRET = PAYPAL_WEBHOOK_ID = PAYPAL_MERCHANT_ID = ""
EASYPOST_API_KEY = ""
EMAIL_HOST = EMAIL_HOST_USER = EMAIL_HOST_PASSWORD = ""
