from django.conf import settings
from django.middleware.locale import LocaleMiddleware


class StorefrontLocaleMiddleware(LocaleMiddleware):
    """Default the international storefront to English; respect explicit choices.

    The dashboard still follows the browser's language. No language cookie or
    Accept-Language preference is changed permanently.
    """

    def process_request(self, request):
        is_dashboard = request.path_info.startswith("/dashboard/")
        has_choice = settings.LANGUAGE_COOKIE_NAME in request.COOKIES
        if is_dashboard or has_choice:
            return super().process_request(request)
        original = request.META.get("HTTP_ACCEPT_LANGUAGE")
        request.META["HTTP_ACCEPT_LANGUAGE"] = settings.LANGUAGE_CODE
        try:
            return super().process_request(request)
        finally:
            if original is None:
                request.META.pop("HTTP_ACCEPT_LANGUAGE", None)
            else:
                request.META["HTTP_ACCEPT_LANGUAGE"] = original
