"""Carrier links and optional READ-ONLY EasyPost SDK tracking.

No labels are purchased, no tracker is registered and no shipping-refund API
is called. The operator can link an existing tracker from their own account.
"""
import re
import uuid
from datetime import timezone as datetime_timezone
from urllib.parse import quote

import easypost
from django.conf import settings
from django.utils.dateparse import parse_datetime
from django.utils import timezone

from store.models import FulfilmentShipment
from store.fulfilment_service import FulfilmentError, update_shipment


def carrier_url(carrier, number):
    token = quote(number, safe="")
    templates = {
        "ups": "https://www.ups.com/track?tracknum={}",
        "fedex": "https://www.fedex.com/fedextrack/?trknbr={}",
        "dhl": "https://www.dhl.com/global-en/home/tracking.html?tracking-id={}",
        "usps": "https://tools.usps.com/go/TrackConfirmAction?tLabels={}",
        "royalmail": "https://www.royalmail.com/track-your-item#/tracking-results/{}",
    }
    return templates[carrier].format(token) if carrier in templates else ""


class EasyPostTracking:
    def __init__(self):
        if not settings.EASYPOST_API_KEY:
            raise FulfilmentError("EasyPost is not configured. Manual tracking remains available.")
        self.client = easypost.EasyPostClient(settings.EASYPOST_API_KEY, timeout=10)

    def retrieve(self, tracker_id):
        if not re.fullmatch(r"trk_[A-Za-z0-9]{1,60}", tracker_id):
            raise FulfilmentError("Enter an existing EasyPost tracker ID.")
        try:
            return self.client.tracker.retrieve(tracker_id).to_dict()
        except Exception as exc:
            raise FulfilmentError("EasyPost tracking is temporarily unavailable. The saved shipment has not been changed.") from exc


def sync_tracking(pk, user=None):
    parcel = FulfilmentShipment.objects.get(pk=pk)
    data = EasyPostTracking().retrieve(parcel.easypost_tracker_id)
    accepted = {"ups": {"ups"}, "fedex": {"fedex", "fedexsmartpost"}, "dhl": {"dhl", "dhlexpress", "dhlglobalmail"}, "usps": {"usps"}, "royalmail": {"royalmail"}}
    if data.get("id") != parcel.easypost_tracker_id or data.get("tracking_code") != parcel.tracking_number:
        raise FulfilmentError("The provider tracker does not match this parcel.")
    if parcel.carrier != "other" and str(data.get("carrier", "")).lower() not in accepted.get(parcel.carrier, set()):
        raise FulfilmentError("The provider carrier does not match this parcel.")
    statuses = {"pre_transit": "dispatched", "in_transit": "in_transit", "out_for_delivery": "out_for_delivery", "delivered": "delivered", "available_for_pickup": "in_transit", "return_to_sender": "returned", "failure": "exception", "cancelled": "exception", "error": "exception"}
    status = statuses.get(data.get("status"))
    if not status:
        raise FulfilmentError("The provider has no actionable tracking state yet.")
    try:
        occurred = parse_datetime(data.get("updated_at", ""))
    except (ValueError, TypeError):
        occurred = None
    if not occurred:
        raise FulfilmentError("The provider tracking update has no valid timestamp.")
    if timezone.is_naive(occurred):
        occurred = timezone.make_aware(occurred, datetime_timezone.utc)
    request_id = uuid.uuid5(uuid.NAMESPACE_URL, f"easypost:{parcel.pk}:{occurred.isoformat()}:{status}")
    return update_shipment(parcel.pk, request_id, status, "Tracking status checked using EasyPost.", user=user, source="easypost", provider_time=occurred)
