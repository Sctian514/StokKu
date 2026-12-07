from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.permissions import require_operator

from .catalog import catalog_rows
from .forms import HistoryFilter
from .models import Product, StockMovement
from .serializers import (
    MovementInputSerializer,
    ProductSerializer,
    StockMovementSerializer,
)
from .services import archive_entry


class OperatorPermission(BasePermission):
    def has_permission(self, request, view) -> bool:
        if not request.user.is_authenticated:
            return False
        require_operator(request.user, admin_only=view.action not in view.staff_actions)
        return True


@extend_schema_view(
    list=extend_schema(
        description="Produk aktif untuk ADMIN dan STAFF. ADMIN dapat menampilkan arsip.",
        parameters=[
            OpenApiParameter("q", str),
            OpenApiParameter("category", int),
            OpenApiParameter("supplier", int),
            OpenApiParameter("status", str, enum=["active", "inactive", "all"]),
            OpenApiParameter(
                "sort", str, enum=["name", "-name", "sku", "stock", "-stock"]
            ),
            OpenApiParameter(
                "low", str, enum=["1"], description="Hanya stok menipis atau habis."
            ),
        ],
    ),
    retrieve=extend_schema(
        description="STAFF dapat membaca produk aktif. ADMIN juga dapat membaca produk arsip."
    ),
    create=extend_schema(description="ADMIN. Produk baru memiliki saldo nol."),
    update=extend_schema(
        description="ADMIN. Perbarui atribut produk. Saldo berubah melalui transaksi stok."
    ),
    partial_update=extend_schema(
        description="ADMIN. Ubah atribut terpilih atau aktifkan kembali produk."
    ),
    destroy=extend_schema(
        description="ADMIN. Arsipkan produk dan pertahankan riwayatnya."
    ),
)
class ProductViewSet(viewsets.ModelViewSet):
    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    permission_classes = (OperatorPermission,)
    staff_actions = ("list", "retrieve", "metadata")

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()
        admin = self.request.user.role == "ADMIN"
        if self.action == "list":
            params = self.request.query_params
            return catalog_rows(
                "products", params, admin=admin, low=params.get("low") == "1"
            )
        return self.queryset.all() if admin else self.queryset.filter(is_active=True)

    def perform_destroy(self, instance: Product) -> None:
        archive_entry(entry=instance, actor=self.request.user)


@extend_schema_view(
    list=extend_schema(
        description="ADMIN. Riwayat transaksi dari yang paling baru.",
        parameters=[
            OpenApiParameter("product", int),
            OpenApiParameter("movement_type", str, enum=StockMovement.Type.values),
            OpenApiParameter("start", OpenApiTypes.DATE),
            OpenApiParameter("end", OpenApiTypes.DATE),
        ],
    ),
    retrieve=extend_schema(
        description="ADMIN. Detail pergerakan stok yang sudah tercatat."
    ),
)
class StockMovementViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    queryset = StockMovement.objects.all()
    serializer_class = StockMovementSerializer
    permission_classes = (OperatorPermission,)
    staff_actions = ("create",)

    def get_serializer_class(self):
        if self.action == "create":
            return MovementInputSerializer
        return StockMovementSerializer

    def get_queryset(self):
        if self.action != "list" or getattr(self, "swagger_fake_view", False):
            return self.queryset.all()
        filters = HistoryFilter(self.request.query_params)
        if not filters.is_valid():
            raise ValidationError(filters.errors)
        return filters.filtered_rows()

    @extend_schema(
        request=MovementInputSerializer,
        responses={201: StockMovementSerializer},
        description="ADMIN dan STAFF. Kirim jumlah positif untuk IN atau OUT. Respons OUT menyimpan jumlah negatif. Penyesuaian dibuat melalui finalisasi opname.",
    )
    def create(self, request: Request) -> Response:
        form = self.get_serializer(data=request.data)
        form.is_valid(raise_exception=True)
        movement = form.save()
        return Response(
            StockMovementSerializer(movement).data, status=status.HTTP_201_CREATED
        )
