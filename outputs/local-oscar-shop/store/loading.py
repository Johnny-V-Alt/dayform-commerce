from importlib import import_module
from oscar.core.loading import default_class_loader


def checkout_class_loader(module_label, classnames, module_prefix):
    modules = {"shipping.repository": "store.checkout_shipping", "checkout.calculators": "store.checkout_pricing", "order.utils": "store.checkout_order", "order.processing": "store.payment_processing", "dashboard.orders.views": "store.payment_dashboard"}
    overrides = modules.get(module_label)
    if not overrides:
        return default_class_loader(module_label, classnames, module_prefix)
    module = import_module(overrides)
    return [getattr(module, name) if hasattr(module, name) else default_class_loader(module_label, [name], module_prefix)[0] for name in classnames]
