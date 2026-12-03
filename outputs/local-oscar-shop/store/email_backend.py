"""Thin adapters around Post Office's original queue and Django SMTP code."""
import uuid
from copy import copy
from email.utils import parseaddr
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail.backends.smtp import EmailBackend as SMTPBackend
from django.db import transaction
from post_office.backends import EmailBackend as PostOfficeBackend
from post_office.models import Email


class QueuedEmailBackend(PostOfficeBackend):
    def __init__(self, *args, mode=None, notification_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.mode = mode or settings.STOREFRONT_EMAIL_MODE
        self.notification_id = notification_id
        self.emails = []

    def send_messages(self, email_messages):
        # Preserve native MIME extraction, attachment handling and queue
        # creation. Pin each row's transport so a later configuration switch
        # cannot send an old local-test message to a real address.
        if self.mode not in {"local", "smtp"}:
            raise ImproperlyConfigured("Email mode must be local or smtp.")
        tokens, prepared = [], []
        for message in email_messages or []:
            token = str(uuid.uuid4())
            message = copy(message)
            message.extra_headers = dict(message.extra_headers)
            message.extra_headers["X-Dayform-Queue-ID"] = token
            if self.notification_id:
                message.extra_headers["X-Dayform-Notification"] = str(self.notification_id)
            tokens.append(token)
            # Post Office treats message strings as Django templates. Oscar
            # already rendered them, so preserve customer text literally on
            # that second pass (including any {{ ... }} or {% ... %} input).
            def literal(value):
                marker = "queued_" + uuid.uuid4().hex
                return "{% verbatim " + marker + " %}" + value + "{% endverbatim " + marker + " %}"
            message.subject, message.body = literal(message.subject), literal(message.body)
            if hasattr(message, "alternatives"):
                message.alternatives = [(literal(value) if mimetype == "text/html" else value, mimetype) for value, mimetype in message.alternatives]
            prepared.append(message)
        with transaction.atomic():
            result = super().send_messages(prepared)
            for token in tokens:
                email = Email.objects.get(**{"headers__X-Dayform-Queue-ID": token})
                email.backend_alias = self.mode
                email.save(update_fields=["backend_alias"])
                self.emails.append(email)
        return result


class LocalCaptureBackend(SMTPBackend):
    def __init__(self, *args, **kwargs):
        super().__init__(host="127.0.0.1", port=1025, username="", password="", use_tls=False, use_ssl=False, timeout=5, **kwargs)


class ConfiguredSMTPBackend(SMTPBackend):
    def __init__(self, *args, **kwargs):
        origin = urlsplit(settings.STOREFRONT_EMAIL_BASE_URL)
        address = parseaddr(settings.DEFAULT_FROM_EMAIL)[1]
        if (settings.STOREFRONT_EMAIL_MODE != "smtp" or not settings.EMAIL_HOST
                or not settings.EMAIL_HOST_USER or not settings.EMAIL_HOST_PASSWORD
                or not (settings.EMAIL_USE_TLS ^ settings.EMAIL_USE_SSL)
                or origin.scheme != "https" or not origin.hostname
                or not address or address.endswith((".test", ".invalid", ".localhost"))):
            raise ImproperlyConfigured("Configure SMTP mode, credentials, one TLS method, HTTPS store origin and a real sender before external delivery.")
        super().__init__(*args, **kwargs)
