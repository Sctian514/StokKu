from dataclasses import dataclass

from django.db.models import F, Q, QuerySet
from django.http import Http404, QueryDict

from .forms import CatalogForm, CategoryForm, ProductForm, SupplierForm
from .models import Product


@dataclass(frozen=True)
class Catalog:
    title: str
    form: type[CatalogForm]
    search_fields: tuple[str, ...]

    @property
    def model(self):
        return self.form.Meta.model


CATALOGS = {
    "products": Catalog(
        "Produk", ProductForm, ("sku", "name", "category__name", "supplier__name")
    ),
    "categories": Catalog("Kategori", CategoryForm, ("name", "description")),
    "suppliers": Catalog(
        "Pemasok", SupplierForm, ("name", "phone", "email", "address")
    ),
}


def get_catalog(kind: str) -> Catalog:
    try:
        return CATALOGS[kind]
    except KeyError as exc:
        raise Http404 from exc


def catalog_rows(kind: str, params: QueryDict, *, admin: bool, low: bool) -> QuerySet:
    catalog = get_catalog(kind)
    rows = catalog.model.objects.all()
    status = params.get("status", "active") if admin and not low else "active"
    if status != "all":
        rows = rows.filter(is_active=status != "inactive")
    query = params.get("q", "").strip()
    if query:
        match = Q()
        for field in catalog.search_fields:
            match |= Q(**{f"{field}__icontains": query})
        rows = rows.filter(match)

    sorts = {"name", "-name"}
    if catalog.model is Product:
        rows = rows.select_related("category", "supplier")
        sorts.update({"stock", "-stock", "sku"})
        if low:
            rows = rows.filter(stock__lte=F("min_stock"))
        for field in ("category", "supplier"):
            value = params.get(field)
            if value:
                if not value.isascii() or not value.isdecimal() or len(value) > 19:
                    return rows.none()
                rows = rows.filter(**{f"{field}_id": int(value)})
    sort = params.get("sort")
    return rows.order_by(sort if sort in sorts else "name", "pk")
