from oscar.apps.catalogue.apps import CatalogueConfig
from oscar.apps.search.apps import SearchConfig


class StoreCatalogueConfig(CatalogueConfig):
    def ready(self):
        super().ready()
        from store.browse import CatalogueBrowseView, CategoryBrowseView
        self.catalogue_view = CatalogueBrowseView
        self.category_view = CategoryBrowseView


class StoreSearchConfig(SearchConfig):
    def ready(self):
        super().ready()
        from store.browse import CatalogueBrowseView
        self.search_view = CatalogueBrowseView
