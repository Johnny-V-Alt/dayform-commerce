def checkout_settings_access(user, *args, **kwargs):
    return user.is_active and user.is_staff and user.has_perm("store.view_deliveryservice")


def payments_access(user, *args, **kwargs):
    return user.is_active and user.is_staff and user.has_perm("store.view_paypalpayment")


def fulfilment_access(user, *args, **kwargs):
    return user.is_active and user.is_staff and user.has_perm("store.view_fulfilmentshipment")


def notifications_access(user, *args, **kwargs):
    return user.is_active and user.is_staff and user.has_perm("store.view_ordernotification")


def product_agents_access(user, *args, **kwargs):
    return user.is_active and user.is_staff and user.has_perm("store.view_productagentrun") and user.has_perm("catalogue.view_product")
