from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import SimpleRouter

from .api import ProductViewSet, StockMovementViewSet

app_name = "api"
router = SimpleRouter()
router.register("products", ProductViewSet, basename="product")
router.register("stock-movements", StockMovementViewSet, basename="movement")
urlpatterns = [
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="api:schema"), name="docs"),
    *router.urls,
]
