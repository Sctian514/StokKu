from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from django.views.decorators.vary import vary_on_headers

from apps.accounts.models import User
from apps.accounts.permissions import admin_required, require_operator

from . import services
from .catalog import catalog_rows, get_catalog
from .forms import CountForm, HistoryFilter, MovementForm, OpnameForm
from .models import Category, Product, StockOpname, Supplier


def form_page(request, form, title):
    return render(request, "inventory/form.html", {"form": form, "title": title})


def service_action(form, action, **kwargs):
    try:
        return action(**kwargs)
    except ValidationError as exc:
        form.add_error(None, " ".join(exc.messages))
        return None


@login_required
@require_GET
@vary_on_headers("HX-Target", "HX-History-Restore-Request")
def catalog_list(request: HttpRequest, kind: str, low: bool = False) -> HttpResponse:
    catalog = get_catalog(kind)
    require_operator(request.user, admin_only=kind != "products")
    admin = request.user.role == User.Role.ADMIN
    rows = catalog_rows(kind, request.GET, admin=admin, low=low)
    context = {
        "title": "Stok menipis" if low else catalog.title,
        "kind": kind,
        "low": low,
        "page": Paginator(rows, 15).get_page(request.GET.get("page")),
    }
    template = "inventory/catalog.html"
    if request.headers.get("HX-Target") == "results" and not request.headers.get(
        "HX-History-Restore-Request"
    ):
        template = "inventory/results.html"
    elif kind == "products":
        context.update(
            categories=Category.objects.order_by("name"),
            suppliers=Supplier.objects.order_by("name"),
        )
    return render(request, template, context)


@admin_required
@require_http_methods(["GET", "POST"])
def catalog_edit(
    request: HttpRequest, kind: str, pk: int | None = None
) -> HttpResponse:
    catalog = get_catalog(kind)
    row = get_object_or_404(catalog.model, pk=pk) if pk else None
    form = catalog.form(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        instance=row,
    )
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                form.save()
        except IntegrityError:
            form.add_error(
                None, "Data gagal disimpan. Periksa keunikan data dan pilihan terkait."
            )
        else:
            messages.success(request, f"{catalog.title} berhasil disimpan.")
            return redirect("inventory:list", kind=kind)
    return form_page(
        request, form, f"{'Edit' if pk else 'Tambah'} {catalog.title.lower()}"
    )


@admin_required
@require_http_methods(["GET", "POST"])
def archive(request: HttpRequest, kind: str, pk: int) -> HttpResponse:
    catalog = get_catalog(kind)
    row = get_object_or_404(catalog.model, pk=pk)
    if request.method == "POST":
        services.archive_entry(entry=row, actor=request.user)
        messages.success(request, f"{row.name} telah diarsipkan.")
        return redirect("inventory:list", kind=kind)
    return render(request, "inventory/archive.html", {"row": row, "kind": kind})


@login_required
@require_GET
def product_detail(request: HttpRequest, pk: int) -> HttpResponse:
    rows = Product.objects.select_related("category", "supplier")
    if request.user.role != User.Role.ADMIN:
        rows = rows.filter(is_active=True)
    return render(
        request, "inventory/product.html", {"product": get_object_or_404(rows, pk=pk)}
    )


@login_required
@require_http_methods(["GET", "POST"])
def movement(request: HttpRequest) -> HttpResponse:
    form = MovementForm(
        request.POST if request.method == "POST" else None,
        initial={"product": request.GET.get("product")},
    )
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data.copy()
        product = data.pop("product")
        if service_action(
            form,
            services.record_movement,
            actor=request.user,
            product_id=product.pk,
            **data,
        ):
            messages.success(request, "Transaksi stok tersimpan.")
            return redirect("inventory:product", pk=product.pk)
    return form_page(request, form, "Catat transaksi stok")


@admin_required
@require_GET
def history(request: HttpRequest) -> HttpResponse:
    form = HistoryFilter(request.GET)
    rows = form.filtered_rows()
    return render(
        request,
        "inventory/history.html",
        {
            "form": form,
            "page": Paginator(rows, 25).get_page(request.GET.get("page")),
        },
    )


@admin_required
@require_http_methods(["GET", "POST"])
def opnames(request: HttpRequest) -> HttpResponse:
    form = OpnameForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        opname = services.create_opname(actor=request.user, **form.cleaned_data)
        return redirect("inventory:opname", pk=opname.pk)
    rows = StockOpname.objects.order_by("-created_at", "-pk")
    return render(
        request,
        "inventory/opnames.html",
        {
            "form": form,
            "page": Paginator(rows, 15).get_page(request.GET.get("page")),
        },
    )


@admin_required
@require_http_methods(["GET", "POST"])
def opname_detail(request: HttpRequest, pk: int) -> HttpResponse:
    opname = get_object_or_404(StockOpname, pk=pk)
    form = CountForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        item = service_action(
            form,
            services.record_count,
            opname_id=pk,
            actor=request.user,
            product_id=form.cleaned_data["product"].pk,
            counted_stock=form.cleaned_data["counted_stock"],
        )
        if item is not None:
            messages.success(request, "Hasil hitung tersimpan.")
            return redirect("inventory:opname", pk=pk)
    return render(
        request,
        "inventory/opname.html",
        {
            "opname": opname,
            "form": form,
            "items": opname.items.select_related("product").order_by("product__name"),
        },
    )


@admin_required
@require_POST
def finalize(request: HttpRequest, pk: int) -> HttpResponse:
    get_object_or_404(StockOpname, pk=pk)
    try:
        services.finalize_opname(opname_id=pk, actor=request.user)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(request, "Opname berhasil difinalisasi.")
    return redirect("inventory:opname", pk=pk)
