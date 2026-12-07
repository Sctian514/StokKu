from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.permissions import require_operator

from .models import (
    Category,
    Product,
    StockMovement,
    StockOpname,
    StockOpnameItem,
    Supplier,
)

MAX_STOCK = 2**31 - 1


def archive_entry(*, entry: Product | Category | Supplier, actor: User) -> None:
    require_operator(actor, admin_only=True)
    entry.is_active = False
    entry.save(update_fields=["is_active", "updated_at"])


def _locked_product(product_id: int) -> Product:
    try:
        product = Product.objects.select_for_update().get(pk=product_id)
    except Product.DoesNotExist as exc:
        raise ValidationError("Produk tidak ditemukan.") from exc
    if not product.is_active:
        raise ValidationError(f"Produk {product.sku} sudah dinonaktifkan.")
    return product


def _locked_draft(opname_id: int) -> StockOpname:
    try:
        opname = StockOpname.objects.select_for_update().get(pk=opname_id)
    except StockOpname.DoesNotExist as exc:
        raise ValidationError("Opname tidak ditemukan.") from exc
    if opname.status != StockOpname.Status.DRAFT:
        raise ValidationError("Opname sudah difinalisasi.")
    return opname


def _apply_change(
    product: Product,
    movement_type: str,
    delta: int,
    actor: User,
    reference: str,
    note: str,
) -> StockMovement:
    """Caller holds the product row lock inside the enclosing transaction."""
    before = product.stock
    after = before + delta
    if after < 0:
        raise ValidationError(
            f"Stok {product.sku} tidak cukup. Tersedia {before}, diminta {-delta}."
        )
    if after > MAX_STOCK:
        raise ValidationError(f"Stok {product.sku} melebihi batas {MAX_STOCK}.")

    product.stock = after
    product.save(update_fields=["stock", "updated_at"])
    return StockMovement.objects.create(
        product=product,
        movement_type=movement_type,
        quantity=delta,
        stock_before=before,
        stock_after=after,
        created_by=actor,
        reference=reference,
        note=note,
    )


@transaction.atomic
def record_movement(
    *,
    product_id: int,
    movement_type: str,
    quantity: int,
    actor: User,
    reference: str = "",
    note: str = "",
) -> StockMovement:
    """Record a receipt or issue. Both accept a positive quantity."""
    require_operator(actor)
    if movement_type not in (StockMovement.Type.IN, StockMovement.Type.OUT):
        raise ValidationError("Pilih pergerakan stok masuk atau keluar.")
    if type(quantity) is not int or not 1 <= quantity <= MAX_STOCK:
        raise ValidationError(
            "Jumlah harus berupa bilangan bulat positif dalam batas stok."
        )
    if len(reference) > StockMovement._meta.get_field("reference").max_length:
        raise ValidationError("Referensi terlalu panjang.")
    product = _locked_product(product_id)
    delta = quantity if movement_type == StockMovement.Type.IN else -quantity
    return _apply_change(product, movement_type, delta, actor, reference, note)


def create_opname(*, actor: User, note: str = "") -> StockOpname:
    require_operator(actor, admin_only=True)
    return StockOpname.objects.create(
        code=f"OP-{uuid4().hex.upper()}", created_by=actor, note=note
    )


@transaction.atomic
def record_count(
    *,
    opname_id: int,
    product_id: int,
    counted_stock: int,
    actor: User,
) -> StockOpnameItem:
    """Save a physical count against the current locked balance."""
    require_operator(actor, admin_only=True)
    if type(counted_stock) is not int or not 0 <= counted_stock <= MAX_STOCK:
        raise ValidationError(
            "Hasil hitung harus berupa bilangan bulat dalam batas stok."
        )
    opname = _locked_draft(opname_id)
    product = _locked_product(product_id)
    item, _ = StockOpnameItem.objects.update_or_create(
        opname=opname,
        product=product,
        defaults={"system_stock": product.stock, "counted_stock": counted_stock},
    )
    item.refresh_from_db()
    return item


@transaction.atomic
def finalize_opname(*, opname_id: int, actor: User) -> StockOpname:
    require_operator(actor, admin_only=True)
    opname = _locked_draft(opname_id)
    items = list(opname.items.order_by("product_id"))
    if not items:
        raise ValidationError("Isi setidaknya satu hasil hitung sebelum finalisasi.")

    # All finalizers acquire product locks in the same order.
    for item in items:
        product = _locked_product(item.product_id)
        if product.stock != item.system_stock:
            raise ValidationError(
                f"Stok {product.sku} berubah. Hitung ulang produk ini."
            )
        if item.difference:
            _apply_change(
                product,
                StockMovement.Type.ADJUSTMENT,
                item.difference,
                actor,
                opname.code,
                opname.note,
            )

    opname.status = StockOpname.Status.FINALIZED
    opname.finalized_at = timezone.now()
    opname.save(update_fields=["status", "finalized_at", "updated_at"])
    return opname
