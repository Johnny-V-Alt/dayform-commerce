from django.http import Http404
from django.views.generic import TemplateView
from oscar.core.loading import get_model


class HomeView(TemplateView):
    template_name = "store/home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        Product = get_model("catalogue", "Product")
        context["featured_products"] = (
            Product.objects.browsable()
            .select_related("product_class")
            .prefetch_related("images", "stockrecords", "categories")
            .order_by("-priority", "id")[:4]
        )
        return context


class InformationView(TemplateView):
    template_name = "store/information.html"
    page = None

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pages = {
            "about": {
                "eyebrow": "THE IDEA BEHIND DAYFORM",
                "title": "Good things,\nfor ordinary days.",
                "intro": "A notebook for a new thought. A mug for a quiet moment. A bag for whatever comes next.",
                "sections": [
                    ("An everyday point of view", "DAYFORM is a working concept for an independent store of everyday essentials. This preview brings together a small sample collection for the desk, the kitchen and the way home."),
                    ("A collection in progress", "The current products, brand identity and editorial imagery are illustrative. Product prices and availability on the site reflect the sample catalogue. The final collection and brand story will be introduced before a public launch."),
                    ("Take a look around", "You can explore products, use the basket and place a test order. This preview does not collect payments or ship physical orders."),
                ],
            },
            "faq": {
                "eyebrow": "A LITTLE CLARITY",
                "title": "A few things\nto know.",
                "intro": "Everything you need to know about exploring this store preview.",
                "sections": [
                    ("Can I buy something here?", "This is a demonstration store. You can complete a test checkout, but no real payment is collected and no physical order will be dispatched."),
                    ("What currency are the prices in?", "The sample catalogue is priced in Chinese yuan (CNY). The displayed currency is the actual catalogue currency; an international selling currency has not been selected yet."),
                    ("How do I try the checkout?", "Add an available item to your basket, continue to checkout and use fictional contact and address details. Choose an available delivery method, review the item prices, test tax and final total, then place the test order. Please do not use real personal or payment information."),
                    ("Are the product photographs exact?", "The homepage still-life is an illustrative image made for this concept. Catalogue images are sample illustrations or images added through the product dashboard."),
                    ("Where can I find delivery and returns details?", "The Store information page explains the current preview. Delivery destinations, rates and a returns policy will be published when the real store is ready to launch."),
                ],
            },
            "store-information": {
                "eyebrow": "BEFORE YOU CHECK OUT",
                "title": "A store preview.\nMade to explore.",
                "intro": "Clear information, without promises we cannot yet make.",
                "sections": [
                    ("Orders and payments", "All orders on this preview are test orders. No card details are requested and no real payment is collected. Test order totals are calculated from the sample catalogue."),
                    ("Delivery and tax", "No physical orders are dispatched from this preview. Checkout calculates delivery and tax from clearly labelled test rules for the selected destination and basket. Delivery times and rates are illustrative. Destinations without a complete configured quote cannot complete checkout. These values are not real carrier quotations or official tax rates."),
                    ("Returns and refunds", "There are no physical purchases or collected payments to return or refund in this preview. The real store's returns terms will be published before launch."),
                    ("Contact and personal information", "Customer-service contact details will be published before a public launch. For now, please use fictional details when trying the checkout. Order confirmation emails are saved locally and are not sent to an external mailbox."),
                ],
            },
        }
        if self.page not in pages:
            raise Http404()
        context["info"] = pages[self.page]
        return context
