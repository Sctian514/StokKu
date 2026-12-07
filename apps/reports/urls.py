from django.urls import path

from . import views

app_name = "reports"
urlpatterns = [
    path("dashboard/", views.dashboard, name="dashboard"),
    path("reports/stock.xlsx", views.stock_export, name="stock"),
    path("reports/movements.xlsx", views.movement_export, name="movements"),
]
