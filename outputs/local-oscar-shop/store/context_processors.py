from django.conf import settings
from oscar.core.loading import get_model


def storefront(request):
    Category = get_model("catalogue", "Category")
    return {
        "store_categories": Category.objects.browsable().filter(depth=1).order_by("path")[:6],
        "store_brand": settings.STOREFRONT_BRAND,
        "store_demo": True,
        "store_currency": settings.OSCAR_DEFAULT_CURRENCY,
        "store_paypal_staging": getattr(settings, "STOREFRONT_PAYPAL_STAGING", False),
        "store_offline_qa": getattr(settings, "STOREFRONT_OFFLINE_QA", False),
    }
