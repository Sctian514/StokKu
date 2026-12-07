from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework import serializers

from .models import Product, StockMovement
from .services import MAX_STOCK, record_movement


class ProductSerializer(serializers.ModelSerializer):
    cost_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal(0)
    )
    sell_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal(0)
    )
    is_low_stock = serializers.BooleanField(read_only=True)

    class Meta:
        model = Product
        fields = (
            "id",
            "sku",
            "name",
            "category",
            "supplier",
            "unit",
            "cost_price",
            "sell_price",
            "stock",
            "min_stock",
            "image",
            "is_active",
            "is_low_stock",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("stock", "created_at", "updated_at")

    def validate(self, attrs: dict) -> dict:
        if "stock" in self.initial_data:
            raise serializers.ValidationError(
                {"stock": "Gunakan transaksi untuk mengubah stok."}
            )
        for field in ("category", "supplier"):
            related = attrs.get(field)
            existing_id = getattr(self.instance, f"{field}_id", None)
            if related and not related.is_active and related.pk != existing_id:
                raise serializers.ValidationError(
                    {field: "Pilih data yang masih aktif."}
                )
        return attrs

    def save(self, **kwargs) -> Product:
        try:
            with transaction.atomic():
                return super().save(**kwargs)
        except IntegrityError as exc:
            if getattr(exc.__cause__, "sqlstate", None) == "23505":
                raise serializers.ValidationError(
                    {"sku": "SKU sudah digunakan."}
                ) from exc
            raise

    def update(self, instance: Product, validated_data: dict) -> Product:
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save(update_fields=[*validated_data, "updated_at"])
        instance.refresh_from_db()
        return instance


class MovementInputSerializer(serializers.Serializer):
    product = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    movement_type = serializers.ChoiceField(
        choices=(StockMovement.Type.IN, StockMovement.Type.OUT)
    )
    quantity = serializers.IntegerField(min_value=1, max_value=MAX_STOCK)
    reference = serializers.CharField(max_length=100, required=False, allow_blank=True)
    note = serializers.CharField(required=False, allow_blank=True)

    def create(self, validated_data: dict) -> StockMovement:
        product_id = validated_data.pop("product")
        try:
            return record_movement(
                actor=self.context["request"].user,
                product_id=product_id,
                **validated_data,
            )
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                {"detail": " ".join(exc.messages)}
            ) from exc


class StockMovementSerializer(serializers.ModelSerializer):
    class Meta:
        model = StockMovement
        fields = (
            "id",
            "product",
            "movement_type",
            "quantity",
            "stock_before",
            "stock_after",
            "reference",
            "note",
            "created_by",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields
