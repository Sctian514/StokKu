from django.http import FileResponse, HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET

from apps.accounts.permissions import admin_required
from apps.inventory.catalog import catalog_rows
from apps.inventory.forms import HistoryFilter

from .dashboard import dashboard_data
from .exports import (
    MOVEMENT_COLUMNS,
    STOCK_COLUMNS,
    movement_rows,
    stock_rows,
    workbook_file,
)


@admin_required
@require_GET
def dashboard(request: HttpRequest) -> HttpResponse:
    return render(
        request, "reports/dashboard.html", dashboard_data(timezone.localdate())
    )


def download(title, columns, rows) -> FileResponse:
    return FileResponse(
        workbook_file(title, columns, rows),
        as_attachment=True,
        filename=f"StokKu-{title}-{timezone.localdate().isoformat()}.xlsx",
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@admin_required
@require_GET
def stock_export(request: HttpRequest) -> FileResponse:
    products = catalog_rows(
        "products", request.GET, admin=True, low=request.GET.get("low") == "1"
    )
    return download(
        "Stok", STOCK_COLUMNS, stock_rows(products.iterator(chunk_size=1000))
    )


@admin_required
@require_GET
def movement_export(request: HttpRequest) -> HttpResponse:
    form = HistoryFilter(request.GET)
    if not form.is_valid():
        return render(request, "inventory/history.html", {"form": form}, status=400)
    rows = form.filtered_rows().iterator(chunk_size=1000)
    return download("Pergerakan", MOVEMENT_COLUMNS, movement_rows(rows))
