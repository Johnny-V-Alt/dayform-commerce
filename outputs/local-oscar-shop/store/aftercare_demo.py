"""Fictional, explicitly demo-only order fixture for tests and presentations."""
import uuid
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from oscar.core.loading import get_model
from . import fulfilment_service as f
from .models import FulfilmentShipment, ShipmentUpdate


def seed_order(user=None, number=None):
    if settings.STOREFRONT_CHECKOUT_MODE != 'demo':
        raise ValueError('demo_only')
    Order, Line = get_model('order', 'Order'), get_model('order', 'Line')
    order = Order.objects.create(number=number or 'AGENT-' + uuid.uuid4().hex[:10], user=user,
        site_id=settings.SITE_ID, total_incl_tax='40.00', total_excl_tax='40.00',
        shipping_incl_tax=0, shipping_excl_tax=0, currency='CNY', status='Shipped',
        guest_email='demo-buyer@example.test', date_placed=timezone.now())
    line = Line.objects.create(order=order, title='Everyday Ceramic Mug', partner_sku='DEMO-MUG',
        quantity=2, line_price_incl_tax=40, line_price_excl_tax=40,
        line_price_before_discounts_incl_tax=40, line_price_before_discounts_excl_tax=40,
        unit_price_incl_tax=20, unit_price_excl_tax=20, num_allocated=0)
    event = get_model('order', 'ShippingEvent').objects.create(order=order, event_type=f.event_type('Dispatched'))
    get_model('order', 'ShippingEventQuantity').objects.create(event=event, line=line, quantity=2)
    parcel = FulfilmentShipment.objects.create(order=order, event=event, carrier='other',
        tracking_number='DEMO-NOT-A-REAL-PARCEL', fingerprint='demo', status='delivered')
    ShipmentUpdate.objects.create(shipment=parcel, status='delivered', note='Fictional demo parcel, not a carrier response.')
    return order
