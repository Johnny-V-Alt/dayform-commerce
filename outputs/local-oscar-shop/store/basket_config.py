from oscar.apps.basket.apps import BasketConfig


class StoreBasketConfig(BasketConfig):
    def ready(self):
        super().ready()
        from store.basket_views import PublicBasketAddView, StoreCartView
        self.add_view = PublicBasketAddView
        self.summary_view = StoreCartView
