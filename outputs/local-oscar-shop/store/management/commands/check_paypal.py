from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from store.paypal_gateway import GatewayError, PayPalGateway, configuration_error


class Command(BaseCommand):
    help = "Check PayPal configuration without displaying credentials or taking payment."

    def add_arguments(self, parser):
        parser.add_argument("--remote", action="store_true", help="Also authenticate with PayPal; no payment is created.")

    def handle(self, *args, **options):
        self.stdout.write(f"Environment: {settings.PAYPAL_ENVIRONMENT}")
        for name in ("PAYPAL_CLIENT_ID", "PAYPAL_CLIENT_SECRET", "PAYPAL_WEBHOOK_ID", "PAYPAL_MERCHANT_ID"):
            self.stdout.write(f"{name}: {'configured' if getattr(settings, name) else 'missing'}")
        error = configuration_error()
        if error:
            raise CommandError(error)
        if not settings.PAYPAL_WEBHOOK_ID:
            self.stdout.write("Public webhook not configured; the local recovery worker must remain running.")
        if options["remote"]:
            try:
                PayPalGateway().client.oauth_2.fetch_token()
                self.stdout.write("PayPal authentication succeeded. No payment was created.")
            except Exception:
                raise CommandError("PayPal authentication failed. Check the environment, credentials and network.")
        self.stdout.write("Local configuration check complete. This is not an end-to-end payment verification.")
