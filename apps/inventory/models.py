from django.conf import settings
from django.db import models
from django.db.models import F, Q

from config.models import TimestampedModel


class Category(TimestampedModel):
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return self.name


class Supplier(TimestampedModel):
    name = models.CharField(max_length=160)
    phone = models.CharField(max_length=32, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return self.name


class Product(TimestampedModel):
    sku = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=200, db_index=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT)
    supplier = models.ForeignKey(
        Supplier, on_delete=models.SET_NULL, null=True, blank=True
    )
    unit = models.CharField(max_length=24, default="pcs")
    cost_price = models.DecimalField(max_digits=12, decimal_places=2)
    sell_price = models.DecimalField(max_digits=12, decimal_places=2)
    stock = models.PositiveIntegerField(default=0)
    min_stock = models.PositiveIntegerField(default=5)
    image = models.ImageField(upload_to="products/%Y/%m/", blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(stock__gte=0), name="product_stock_gte_0"),
            models.CheckConstraint(
                condition=Q(cost_price__gte=0), name="product_cost_price_gte_0"
            ),
            models.CheckConstraint(
                condition=Q(sell_price__gte=0), name="product_sell_price_gte_0"
            ),
        ]

    @property
    def is_low_stock(self) -> bool:
        return self.stock <= self.min_stock

    def __str__(self) -> str:
        return f"{self.sku} · {self.name}"


class StockMovement(TimestampedModel):
    class Type(models.TextChoices):
        IN = "IN", "Masuk"
        OUT = "OUT", "Keluar"
        ADJUSTMENT = "ADJUSTMENT", "Penyesuaian"

    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="movements"
    )
    movement_type = models.CharField(max_length=10, choices=Type)
    quantity = models.IntegerField()
    stock_before = models.PositiveIntegerField()
    stock_after = models.PositiveIntegerField()
    reference = models.CharField(max_length=100, blank=True)
    note = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    class Meta:
        indexes = [
            models.Index(fields=["product", "created_at"], name="movement_product_date_idx")
        ]
        constraints = [
            models.CheckConstraint(condition=~Q(quantity=0), name="movement_qty_nonzero"),
            models.CheckConstraint(
                condition=(
                    Q(movement_type="IN", quantity__gt=0)
                    | Q(movement_type="OUT", quantity__lt=0)
                    | Q(movement_type="ADJUSTMENT")
                ),
                name="movement_valid_direction",
            ),
            models.CheckConstraint(
                condition=Q(stock_after=F("stock_before") + F("quantity")),
                name="movement_balanced",
            ),
        ]


class StockOpname(TimestampedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draf"
        FINALIZED = "FINALIZED", "Final"

    code = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=9, choices=Status, default=Status.DRAFT)
    note = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    finalized_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(status="DRAFT", finalized_at__isnull=True)
                    | Q(status="FINALIZED", finalized_at__isnull=False)
                ),
                name="opname_valid_finalization",
            )
        ]

    def __str__(self) -> str:
        return self.code


class StockOpnameItem(TimestampedModel):
    opname = models.ForeignKey(
        StockOpname, on_delete=models.CASCADE, related_name="items"
    )
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    system_stock = models.PositiveIntegerField()
    counted_stock = models.PositiveIntegerField()
    difference = models.GeneratedField(
        expression=F("counted_stock") - F("system_stock"),
        output_field=models.IntegerField(),
        db_persist=True,
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["opname", "product"], name="opname_unique_product"
            )
        ]
