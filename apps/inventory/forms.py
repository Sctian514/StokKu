from typing import ClassVar

from django import forms
from django.db.models import Q

from .models import Category, Product, StockMovement, Supplier


class CatalogForm(forms.ModelForm):
    def save(self, commit: bool = True):
        row = super().save(commit=False)
        if commit:
            fields = None if row._state.adding else [*self.Meta.fields, "updated_at"]
            row.save(update_fields=fields)
        return row


class CategoryForm(CatalogForm):
    class Meta:
        model = Category
        fields = ("name", "description", "is_active")
        labels: ClassVar[dict[str, str]] = {
            "name": "Nama",
            "description": "Deskripsi",
            "is_active": "Aktif",
        }


class SupplierForm(CatalogForm):
    class Meta:
        model = Supplier
        fields = ("name", "phone", "email", "address", "is_active")
        labels: ClassVar[dict[str, str]] = {
            "name": "Nama",
            "phone": "Telepon",
            "email": "Email",
            "address": "Alamat",
            "is_active": "Aktif",
        }


class ProductForm(CatalogForm):
    class Meta:
        model = Product
        fields = (
            "sku",
            "name",
            "category",
            "supplier",
            "unit",
            "cost_price",
            "sell_price",
            "min_stock",
            "image",
            "is_active",
        )
        labels: ClassVar[dict[str, str]] = {
            "sku": "SKU",
            "name": "Nama produk",
            "category": "Kategori",
            "supplier": "Pemasok",
            "unit": "Satuan",
            "cost_price": "Harga beli",
            "sell_price": "Harga jual",
            "min_stock": "Batas stok menipis",
            "image": "Foto produk",
            "is_active": "Aktif",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in ("category", "supplier"):
            choices = self.fields[field].queryset
            self.fields[field].queryset = choices.filter(
                Q(is_active=True) | Q(pk=getattr(self.instance, f"{field}_id"))
            ).order_by("name", "pk")


class MovementForm(forms.Form):
    product = forms.ModelChoiceField(
        Product.objects.filter(is_active=True).order_by("name"), label="Produk"
    )
    movement_type = forms.ChoiceField(
        choices=StockMovement.Type.choices[:2], label="Jenis transaksi"
    )
    quantity = forms.IntegerField(min_value=1, label="Jumlah")
    reference = forms.CharField(max_length=100, required=False, label="Referensi")
    note = forms.CharField(widget=forms.Textarea, required=False, label="Catatan")


class HistoryFilter(forms.Form):
    product = forms.ModelChoiceField(
        Product.objects.order_by("name"), required=False, label="Produk"
    )
    movement_type = forms.ChoiceField(
        choices=[("", "Semua jenis"), *StockMovement.Type.choices],
        required=False,
        label="Jenis",
    )
    start = forms.DateField(
        required=False,
        label="Dari tanggal",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    end = forms.DateField(
        required=False,
        label="Sampai tanggal",
        widget=forms.DateInput(attrs={"type": "date"}),
    )

    def clean(self):
        data = super().clean()
        if data.get("start") and data.get("end") and data["start"] > data["end"]:
            raise forms.ValidationError(
                "Tanggal akhir harus sama dengan atau sesudah tanggal awal."
            )
        return data

    def filtered_rows(self):
        rows = StockMovement.objects.select_related("product", "created_by").order_by(
            "-created_at", "-pk"
        )
        if self.is_valid():
            for field, lookup in (
                ("product", "product"),
                ("movement_type", "movement_type"),
                ("start", "created_at__date__gte"),
                ("end", "created_at__date__lte"),
            ):
                if value := self.cleaned_data[field]:
                    rows = rows.filter(**{lookup: value})
        else:
            rows = rows.none()
        return rows


class OpnameForm(forms.Form):
    note = forms.CharField(widget=forms.Textarea, required=False, label="Catatan")


class CountForm(forms.Form):
    product = forms.ModelChoiceField(
        Product.objects.filter(is_active=True).order_by("name"), label="Produk"
    )
    counted_stock = forms.IntegerField(min_value=0, label="Jumlah fisik")
