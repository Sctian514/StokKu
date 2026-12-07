from datetime import datetime, timedelta
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from apps.accounts.models import User
from apps.inventory.models import Category, Product, StockMovement
from apps.reports.dashboard import dashboard_data

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin():
    return User.objects.create_user("auditor", role="ADMIN")


@pytest.fixture
def product():
    return Product.objects.create(
        sku="0001",
        name="=Contoh",
        category=Category.objects.create(name="Kertas"),
        unit="rim",
        stock=3,
        min_stock=3,
        cost_price=Decimal("11.75"),
        sell_price=14,
    )


def entry(product, admin, when, kind="IN", note=""):
    with patch("django.utils.timezone.now", return_value=when):
        return StockMovement.objects.create(
            product=product,
            created_by=admin,
            movement_type=kind,
            quantity=-1 if kind == "OUT" else 1,
            stock_before=1,
            stock_after=0 if kind == "OUT" else 2,
            note=note,
        )


def worksheet(response):
    assert response.status_code == 200
    assert ".xlsx" in response["Content-Disposition"]
    return load_workbook(BytesIO(b"".join(response.streaming_content))).active


@pytest.mark.parametrize("route", ["dashboard", "stock", "movements"])
def test_private_reports(client, route):
    url = reverse(f"reports:{route}")
    assert client.get(url).url.endswith(f"?next={url}")
    client.force_login(User.objects.create_user("staff"))
    assert client.get(url).status_code == 403


def test_empty_dashboard(client, admin):
    client.force_login(admin)
    assert client.get("/").url == reverse("reports:dashboard")
    page = client.get(reverse("reports:dashboard"))
    assert page.context["stock_value"] == 0
    assert page.context["transactions"] == 0 and len(page.context["series"]) == 30
    assert "Belum ada transaksi" in page.content.decode()
    assert worksheet(client.get(reverse("reports:stock"))).max_row == 1


def test_dashboard_window_and_ranking(admin, product):
    start = datetime(2026, 11, 1, tzinfo=timezone.get_current_timezone())
    entry(product, admin, start - timedelta(seconds=1))
    entry(product, admin, start)
    entry(product, admin, start + timedelta(days=29, hours=23), "OUT")
    entry(product, admin, start + timedelta(days=30))
    for index in range(6):
        p = Product.objects.create(
            sku=f"Z{index}",
            name="Lain",
            category=product.category,
            stock=1,
            cost_price=1,
            sell_price=1,
            is_active=False,
        )
        entry(p, admin, start, "ADJUSTMENT")
    data = dashboard_data(start.date() + timedelta(days=29))
    assert (data["product_count"], data["low_count"], data["stock_value"]) == (
        1,
        1,
        Decimal("35.25"),
    )
    assert data["transactions"] == 8
    assert data["series"][0]["incoming"] == 1 and data["series"][0]["adjustment"] == 6
    assert data["series"][-1]["outgoing"] == 1
    assert [p["product__sku"] for p in data["leaders"]] == [
        "0001",
        "Z0",
        "Z1",
        "Z2",
        "Z3",
    ]


def test_filtered_stock_export(client, admin, product):
    client.force_login(admin)
    for i in range(17):
        Product.objects.create(
            sku=f"SKU-{i}",
            name="Paket",
            cost_price=2,
            sell_price=3,
            category=product.category,
        )
    sheet = worksheet(client.get(reverse("reports:stock"), {"page": 2}))
    assert sheet.max_row == 19
    sheet = worksheet(client.get(reverse("reports:stock"), {"q": "0001", "low": 1}))
    assert sheet.max_row == 2 and sheet.freeze_panes == "A2"
    assert sheet["A2"].value == "0001" and sheet["B2"].data_type == "s"
    assert sheet["B2"].value == "=Contoh" and sheet["J2"].value == 35.25
    assert sheet.auto_filter.ref == "A1:K2"


def test_filtered_history_export(client, admin, product):
    client.force_login(admin)
    now = timezone.now()
    entry(product, admin, now, "IN", "=Nama")
    entry(product, admin, now, "OUT")
    entry(product, admin, now - timedelta(days=1))
    today = timezone.localdate(now).isoformat()
    params = {
        "start": today,
        "end": today,
        "movement_type": "IN",
        "product": product.pk,
    }
    sheet = worksheet(client.get(reverse("reports:movements"), params))
    assert sheet.max_row == 2 and sheet["E2"].value == 1
    assert sheet["A2"].value.date().isoformat() == today
    assert sheet["I2"].data_type == "s" and sheet["I2"].value == "=Nama"
    assert client.get(reverse("reports:movements"), {"start": "abc"}).status_code == 400
