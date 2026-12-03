from oscar.apps.checkout.apps import CheckoutConfig


class StoreCheckoutConfig(CheckoutConfig):
    def ready(self):
        super().ready()
        from store import checkout_views
        for name in ("index", "shipping_address", "user_address_update", "shipping_method", "payment_method", "payment_details", "thankyou"):
            class_name = {"index": "IndexView", "shipping_address": "ShippingAddressView", "user_address_update": "UserAddressUpdateView", "shipping_method": "ShippingMethodView", "payment_method": "PaymentMethodView", "payment_details": "PaymentDetailsView", "thankyou": "ThankYouView"}[name]
            setattr(self, name + "_view", getattr(checkout_views, class_name))
