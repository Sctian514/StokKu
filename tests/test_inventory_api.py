import json
from io import StringIO

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.inventory.models import Category, Product, StockMovement
from apps.inventory.serializers import ProductSerializer
from apps.inventory.services import record_movement

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin():
    return User.objects.create_user("owner", role="ADMIN")


@pytest.fixture
def staff():
    return User.objects.create_user("staff")


@pytest.fixture
def product():
    return Product.objects.create(
        sku="TEH",
        name="Teh",
        category=Category.objects.create(name="Konsumsi"),
        cost_price=3,
        sell_price=5,
    )


def test_product_lifecycle(admin, product):
    client = APIClient()
    client.force_authenticate(admin)
    url = reverse("api:product-list")
    data = {
        "name": "Kopi",
        "sku": "K-01",
        "category": product.category_id,
        "sell_price": "4.00",
        "cost_price": "2.00",
    }
    assert (
        client.post(url, {**data, "cost_price": "-1"}, format="json").status_code == 400
    )
    assert client.post(url, {**data, "stock": 10}, format="json").status_code == 400
    result = client.post(url, data, format="json")
    assert result.status_code == 201 and result.data["stock"] == 0
    assert client.post(url, data, format="json").status_code == 400
    pk = result.data["id"]
    detail = reverse("api:product-detail", args=[pk])
    record_movement(product_id=pk, movement_type="IN", quantity=6, actor=admin)
    assert (
        client.put(detail, {**data, "name": "Arabika"}, format="json").data["stock"]
        == 6
    )
    assert (
        client.delete(detail).status_code == 204
        and StockMovement.objects.filter(product_id=pk).exists()
    )
    assert [
        row["id"] for row in client.get(url, {"status": "inactive"}).data["results"]
    ] == [pk]
    assert client.patch(detail, {"is_active": True}, format="json").data["is_active"]


def test_product_stock_preserved(admin, product):
    edit = ProductSerializer(product, data={"name": "Baru"}, partial=True)
    assert edit.is_valid()
    record_movement(product_id=product.pk, actor=admin, movement_type="IN", quantity=7)
    assert edit.save().stock == 7


def test_staff_visibility_and_permissions(staff, product):
    client = APIClient()
    url = reverse("api:product-list")
    assert client.get(url).status_code == 401
    client.force_authenticate(staff)
    detail = reverse("api:product-detail", args=[product.pk])
    assert client.get(detail).status_code == 200
    assert client.get(url).data["count"] == 1
    assert client.post(url, {}).status_code == 403
    assert client.patch(detail, {"name": "Ubah"}).status_code == 403
    assert client.delete(detail).status_code == 403
    product.is_active = False
    product.save()
    assert client.get(detail).status_code == 404
    assert client.get(url, {"status": "all"}).data["count"] == 0


def test_transaction_contract(admin, staff, product):
    client = APIClient()
    client.force_authenticate(staff)
    url = reverse("api:movement-list")
    payload = {
        "product": product.pk,
        "quantity": 3,
        "movement_type": "IN",
        "created_by": admin.pk,
    }
    receipt = client.post(url, payload, format="json")
    assert receipt.status_code == 201 and receipt.data["created_by"] == staff.pk
    detail = reverse("api:movement-detail", args=[receipt.data["id"]])
    assert client.get(url).status_code == 403 and client.get(detail).status_code == 403
    assert (
        client.post(
            url, {**payload, "movement_type": "ADJUSTMENT"}, format="json"
        ).status_code
        == 400
    )
    payload["movement_type"] = "OUT"
    issue = client.post(url, payload, format="json")
    assert (
        issue.data["stock_before"],
        issue.data["quantity"],
        issue.data["stock_after"],
    ) == (3, -3, 0)
    error = client.post(url, payload, format="json")
    assert error.status_code == 400 and "tidak cukup" in error.data["detail"]
    assert StockMovement.objects.count() == 2
    client.force_authenticate(admin)
    assert client.get(detail).status_code == 200
    assert client.patch(detail, {"note": "Ubah"}).status_code == 405
    assert client.delete(detail).status_code == 405
    today = timezone.localdate().isoformat()
    result = client.get(
        url,
        {"start": today, "end": today, "movement_type": "OUT", "product": product.pk},
    )
    assert result.data["count"] == 1 and result.data["results"][0]["quantity"] == -3
    assert client.get(url, {"start": "salah"}).status_code == 400


def test_pagination(admin, product):
    Product.objects.bulk_create(
        [
            Product(
                sku=f"X{i:02}",
                name="Satuan",
                category=product.category,
                sell_price=1,
                cost_price=1,
            )
            for i in range(26)
        ]
    )
    client = APIClient()
    client.force_authenticate(admin)
    page = client.get(
        reverse("api:product-list"),
        {"q": "Satuan", "low": "1", "sort": "sku", "page": 2},
    ).data
    assert page["count"] == 26 and page["results"][0]["sku"] == "X25"


def test_session_requires_csrf(staff, product):
    client = Client(enforce_csrf_checks=True)
    client.force_login(staff)
    token = client.get(reverse("api:docs")).cookies["csrftoken"].value
    data = {"product": product.pk, "movement_type": "IN", "quantity": 1}
    url = reverse("api:movement-list")
    assert client.post(url, data, content_type="application/json").status_code == 403
    assert (
        client.post(
            url, data, content_type="application/json", HTTP_X_CSRFTOKEN=token
        ).status_code
        == 201
    )


def test_openapi_contract(client):
    schema = StringIO()
    call_command(
        "spectacular",
        "--validate",
        "--fail-on-warn",
        "--format",
        "openapi-json",
        stdout=schema,
    )
    paths = json.loads(schema.getvalue())["paths"]
    assert set(paths["/api/stock-movements/{id}/"]) == {"get"}
    assert "201" in paths["/api/stock-movements/"]["post"]["responses"]
    assert client.get(reverse("api:schema"), {"format": "json"}).status_code == 200
    assert b"swagger-ui-bundle.js" in client.get(reverse("api:docs")).content
