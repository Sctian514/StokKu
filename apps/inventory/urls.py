from django.urls import path

from . import views

app_name = "inventory"
urlpatterns = [
    path(
        "low-stock/", views.catalog_list, {"kind": "products", "low": True}, name="low"
    ),
    path("stock/new/", views.movement, name="movement"),
    path("stock/history/", views.history, name="history"),
    path("opnames/", views.opnames, name="opnames"),
    path("opnames/<int:pk>/", views.opname_detail, name="opname"),
    path("opnames/<int:pk>/finalize/", views.finalize, name="finalize"),
    path("products/<int:pk>/", views.product_detail, name="product"),
    path("<slug:kind>/", views.catalog_list, name="list"),
    path("<slug:kind>/new/", views.catalog_edit, name="new"),
    path("<slug:kind>/<int:pk>/edit/", views.catalog_edit, name="edit"),
    path("<slug:kind>/<int:pk>/archive/", views.archive, name="archive"),
]
