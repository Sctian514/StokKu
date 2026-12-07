from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connections

from apps.accounts.models import User
from apps.inventory.models import Category, Product, StockMovement, StockOpname
from apps.inventory.services import (
    MAX_STOCK,
    create_opname,
    finalize_opname,
    record_count,
    record_movement,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff() -> User:
    return User.objects.create_user("staff")


@pytest.fixture
def admin() -> User:
    return User.objects.create_user("admin", role=User.Role.ADMIN)


@pytest.fixture
def product() -> Product:
    return Product.objects.create(
        sku="TEH",
        name="Teh",
        category=Category.objects.create(name="Minuman"),
        cost_price=1000,
        sell_price=2000,
    )


def test_receipt_then_issue(product: Product, staff: User) -> None:
    receipt = record_movement(
        product_id=product.pk,
        movement_type="IN",
        quantity=5,
        actor=staff,
        reference="INV-01",
        note="Pengiriman pagi",
    )
    issue = record_movement(
        product_id=product.pk, movement_type="OUT", quantity=5, actor=staff
    )
    product.refresh_from_db()
    assert (receipt.stock_before, receipt.quantity, receipt.stock_after) == (0, 5, 5)
    assert (receipt.created_by, receipt.reference, receipt.note) == (
        staff,
        "INV-01",
        "Pengiriman pagi",
    )
    assert (issue.stock_before, issue.quantity, issue.stock_after) == (5, -5, 0)
    assert product.stock == 0
    assert product.movements.count() == 2


@pytest.mark.parametrize(
    ("kind", "quantity"),
    [
        ("OUT", 1),
        ("IN", 0),
        ("IN", -2),
        ("IN", True),
        ("IN", 1.5),
        ("ADJUSTMENT", 1),
        ("IN", MAX_STOCK + 1),
    ],
)
def test_invalid_movement(
    product: Product, staff: User, kind: str, quantity: object
) -> None:
    with pytest.raises(ValidationError):
        record_movement(
            product_id=product.pk, movement_type=kind, quantity=quantity, actor=staff
        )
    product.refresh_from_db()
    assert product.stock == 0
    assert not product.movements.exists()


def test_inactive_product(product: Product, staff: User) -> None:
    product.is_active = False
    product.save()
    with pytest.raises(ValidationError, match="dinonaktifkan"):
        record_movement(
            product_id=product.pk, movement_type="IN", quantity=1, actor=staff
        )


def test_finalization_and_recount(product: Product, admin: User) -> None:
    opname = create_opname(actor=admin, note="Hitungan pagi")
    with pytest.raises(ValidationError, match="setidaknya satu"):
        finalize_opname(opname_id=opname.pk, actor=admin)
    for value in (2, 4):
        item = record_count(
            opname_id=opname.pk, product_id=product.pk, counted_stock=value, actor=admin
        )
        assert item.difference == value
    assert opname.items.count() == 1
    finalized = finalize_opname(opname_id=opname.pk, actor=admin)
    assert finalized.finalized_at and finalized.status == StockOpname.Status.FINALIZED
    for operation in (
        lambda: finalize_opname(opname_id=opname.pk, actor=admin),
        lambda: record_count(
            opname_id=opname.pk, product_id=product.pk, counted_stock=2, actor=admin
        ),
    ):
        with pytest.raises(ValidationError, match="difinalisasi"):
            operation()
    movement = product.movements.get()
    assert (movement.movement_type, movement.quantity, movement.reference) == (
        "ADJUSTMENT",
        4,
        opname.code,
    )
    assert (movement.created_by, movement.note) == (admin, opname.note)


def test_conflict_rolls_back_whole_opname(product: Product, admin: User) -> None:
    later = Product.objects.create(
        sku="AIR",
        name="Air",
        category=product.category,
        cost_price=1,
        sell_price=2,
    )
    opname = create_opname(actor=admin)
    for entry in (product, later):
        record_count(
            opname_id=opname.pk, product_id=entry.pk, counted_stock=0, actor=admin
        )
    record_count(
        opname_id=opname.pk, product_id=product.pk, counted_stock=2, actor=admin
    )
    record_movement(product_id=later.pk, movement_type="IN", quantity=3, actor=admin)
    with pytest.raises(ValidationError, match="AIR berubah"):
        finalize_opname(opname_id=opname.pk, actor=admin)
    product.refresh_from_db()
    opname.refresh_from_db()
    assert product.stock == 0 and not product.movements.exists()
    assert opname.status == "DRAFT" and opname.finalized_at is None
    record_count(opname_id=opname.pk, product_id=later.pk, counted_stock=1, actor=admin)
    finalize_opname(opname_id=opname.pk, actor=admin)
    assert later.movements.get(movement_type="ADJUSTMENT").quantity == -2


def test_matching_count_skips_adjustment(product: Product, admin: User) -> None:
    opname = create_opname(actor=admin)
    record_count(
        opname_id=opname.pk, product_id=product.pk, counted_stock=0, actor=admin
    )
    finalize_opname(opname_id=opname.pk, actor=admin)
    assert not product.movements.exists()


def test_staff_cannot_manage_opname(product: Product, admin: User, staff: User) -> None:
    opname = create_opname(actor=admin)
    with pytest.raises(PermissionDenied):
        create_opname(actor=staff)
    with pytest.raises(PermissionDenied):
        record_count(
            opname_id=opname.pk, product_id=product.pk, counted_stock=1, actor=staff
        )
    with pytest.raises(PermissionDenied):
        finalize_opname(opname_id=opname.pk, actor=staff)


def race(operation: Callable[[], object]) -> list[str]:
    barrier = Barrier(2)

    def worker() -> str:
        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SET lock_timeout = '5s'")
            barrier.wait(timeout=10)
            operation()
            return "ok"
        except ValidationError as exc:
            return exc.messages[0]
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(worker) for _ in range(2)]
        return [future.result(timeout=20) for future in futures]


@pytest.mark.django_db(transaction=True)
def test_competing_issues(product: Product, staff: User) -> None:
    record_movement(product_id=product.pk, movement_type="IN", quantity=5, actor=staff)
    outcomes = race(
        lambda: record_movement(
            product_id=product.pk,
            movement_type="OUT",
            quantity=4,
            actor=staff,
        )
    )
    assert outcomes.count("ok") == 1
    assert any("Tersedia 1, diminta 4" in outcome for outcome in outcomes)
    product.refresh_from_db()
    assert product.stock == 1 and product.movements.count() == 2


@pytest.mark.django_db(transaction=True)
def test_competing_finalizations(product: Product, admin: User) -> None:
    opname = create_opname(actor=admin)
    record_count(
        opname_id=opname.pk, product_id=product.pk, counted_stock=6, actor=admin
    )
    outcomes = race(lambda: finalize_opname(opname_id=opname.pk, actor=admin))
    assert sorted(outcomes) == ["Opname sudah difinalisasi.", "ok"]
    product.refresh_from_db()
    assert product.stock == 6 and StockMovement.objects.count() == 1
