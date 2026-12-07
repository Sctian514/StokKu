import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.inventory.forms import ProductForm
from apps.inventory.models import (
    Category,
    Product,
    StockMovement,
    StockOpname,
    Supplier,
)
from apps.inventory.services import record_movement

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin() -> User:
    return User.objects.create_user("owner", role=User.Role.ADMIN)


@pytest.fixture
def staff() -> User:
    return User.objects.create_user("worker")


@pytest.fixture
def product() -> Product:
    return Product.objects.create(
        sku="BK-01",
        name="Buku",
        category=Category.objects.create(name="Kertas"),
        supplier=Supplier.objects.create(name="Toko Baru"),
        cost_price=10,
        sell_price=20,
    )


def url(name: str, *args) -> str:
    return reverse("inventory:" + name, args=args)


@pytest.mark.parametrize(
    "kind,data",
    [
        ("categories", {"name": "Alat", "description": "Alat kerja"}),
        ("suppliers", {"name": "Bumi", "address": "Surabaya", "phone": "021"}),
        (
            "products",
            {
                "name": "Pensil",
                "sku": "P-01",
                "unit": "pcs",
                "cost_price": 1,
                "sell_price": 2,
                "min_stock": 5,
            },
        ),
    ],
)
def test_catalog_lifecycle(client, admin, product, kind, data):
    client.force_login(admin)
    fields = {**data, "category": product.category_id, "is_active": "on", "stock": 95}
    initial = client.get(url("new", kind))
    assert initial.status_code == 200 and not initial.context["form"].is_bound
    assert client.post(url("new", kind), fields).status_code == 302
    listing = client.get(url("list", kind), {"q": fields["name"]})
    (row,) = listing.context["page"]
    if kind == "products":
        assert row.stock == 0
    fields["name"] += " lama"
    assert client.post(url("edit", kind, row.pk), fields).status_code == 302
    assert client.get(url("archive", kind, row.pk)).status_code == 200
    assert client.post(url("archive", kind, row.pk)).status_code == 302
    assert (
        not client.get(url("list", kind), {"q": fields["name"]})
        .context["page"]
        .object_list
    )
    (archived,) = client.get(url("list", kind), {"status": "inactive"}).context["page"]
    assert archived.pk == row.pk and archived.name == fields["name"]


def test_product_edit_preserves_concurrent_stock(product, staff):
    form = ProductForm(
        {
            "sku": product.sku,
            "name": "Updated",
            "category": product.category_id,
            "unit": "pcs",
            "cost_price": 1,
            "sell_price": 2,
            "min_stock": 1,
            "is_active": "on",
        },
        instance=product,
    )
    assert form.is_valid()
    record_movement(product_id=product.pk, movement_type="IN", quantity=3, actor=staff)
    form.save()
    product.refresh_from_db()
    assert product.stock == 3


def test_htmx_filters_sort_and_pagination(client, staff, product):
    client.force_login(staff)
    Product.objects.bulk_create(
        [
            Product(
                name=f"Buku {i:02}",
                sku=f"B-{i}",
                category=product.category,
                supplier=product.supplier,
                cost_price=1,
                sell_price=2,
            )
            for i in range(19)
        ]
    )
    params = {
        "q": "bUkU",
        "category": product.category_id,
        "supplier": product.supplier_id,
        "sort": "-name",
        "page": 2,
    }
    response = client.get(
        url("list", "products"),
        params,
        HTTP_HX_TARGET="results",
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200 and b"<html" not in response.content
    assert response.context["page"].paginator.count == 20
    assert [r.name for r in response.context["page"]] == [
        "Buku 03",
        "Buku 02",
        "Buku 01",
        "Buku 00",
        "Buku",
    ]
    assert "category=" in response.content.decode()
    assert b"<html" in client.get(url("list", "products"), params).content
    assert (
        not client.get(url("list", "products"), {"category": "invalid"})
        .context["page"]
        .object_list
    )


def test_staff_access_and_transactions(client, staff, product):
    client.force_login(staff)
    for target in [
        url("list", "categories"),
        url("list", "suppliers"),
        url("new", "products"),
        url("edit", "products", product.pk),
        url("archive", "products", product.pk),
        url("history"),
        url("opnames"),
        url("opname", 1),
        url("finalize", 1),
    ]:
        assert client.get(target).status_code == 403
        expected = (
            405
            if target in (url("list", "categories"), url("list", "suppliers"))
            else 403
        )
        assert client.post(target).status_code == expected
    assert client.get(url("product", product.pk)).status_code == 200
    payload = {"product": product.pk, "movement_type": "IN", "quantity": 4}
    assert client.post(url("movement"), payload).url == url("product", product.pk)
    assert "Menipis" in client.get(url("low")).content.decode()
    payload.update(movement_type="OUT", quantity=5)
    assert "tidak cukup" in client.post(url("movement"), payload).content.decode()
    product.refresh_from_db()
    assert product.stock == 4 and product.movements.count() == 1
    product.is_active = False
    product.save()
    assert client.get(url("product", product.pk)).status_code == 404
    assert (
        not client.get(url("list", "products"), {"status": "all"})
        .context["page"]
        .object_list
    )


def test_opname_and_history(client, admin, product):
    client.force_login(admin)
    created = client.post(url("opnames"), {"note": "Audit"})
    opname = StockOpname.objects.get()
    assert created.url == url("opname", opname.pk)
    client.post(created.url, {"product": product.pk, "counted_stock": 8})
    assert client.post(url("finalize", opname.pk), follow=True).status_code == 200
    product.refresh_from_db()
    assert product.stock == 8 and StockMovement.objects.count() == 1
    today = timezone.localdate().isoformat()
    results = client.get(
        url("history"),
        {
            "product": product.pk,
            "movement_type": "ADJUSTMENT",
            "start": today,
            "end": today,
        },
    )
    assert len(results.context["page"]) == 1
    assert (
        not client.get(url("history"), {"movement_type": "OUT"})
        .context["page"]
        .object_list
    )
    assert client.get(url("history"), {"start": "invalid"}).context["form"].errors
    assert not client.get(url("low")).context["page"].object_list
