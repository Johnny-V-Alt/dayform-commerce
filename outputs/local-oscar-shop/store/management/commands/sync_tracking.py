from django.core.management.base import BaseCommand
from store.models import FulfilmentShipment
from store.fulfilment_tracking import sync_tracking
from store.fulfilment_service import FulfilmentError


class Command(BaseCommand):
    help = "Read existing EasyPost trackers. Does not create trackers or purchase labels."

    def handle(self, *args, **options):
        checked, deferred = 0, 0
        for parcel in FulfilmentShipment.objects.exclude(easypost_tracker_id="").exclude(status__in={"delivered", "returned"}).order_by("created_at")[:25]:
            try:
                sync_tracking(parcel.pk)
                checked += 1
            except FulfilmentError:
                deferred += 1
        self.stdout.write(f"Tracking checks: confirmed={checked}, deferred={deferred}. No labels purchased.")
