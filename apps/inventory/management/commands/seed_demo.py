import secrets

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from apps.accounts.models import User
from apps.inventory.models import Category, Product, StockMovement, Supplier
from apps.inventory.services import record_movement

# SKU, name, category, unit, unit cost, unit price, received, issued.
PRODUCTS = (
    ("DEMO-KOP", "Kopi Arabika Gayo", "Kopi & teh", "bungkus", 58000, 75000, 36, 12),
    ("DEMO-TEH", "Teh Melati", "Kopi & teh", "box", 18000, 25000, 20, 16),
    ("DEMO-GUL", "Gula Aren", "Bahan minuman", "kg", 24000, 32000, 15, 15),
    ("DEMO-SUS", "Susu Oat", "Bahan minuman", "kotak", 29000, 38000, 48, 8),
    ("DEMO-GEL", "Gelas Kertas 250 ml", "Kemasan", "pak", 22000, 30000, 32, 9),
    ("DEMO-FIL", "Filter Kopi V60", "Peralatan seduh", "box", 31000, 43000, 12, 7),
)


class Command(BaseCommand):
    help = "Tambahkan akun, katalog dan transaksi demo. Tampilkan sandi akun baru satu kali."

    def handle(self, *args, **options) -> None:
        credentials = []
        added = 0
        with transaction.atomic():
            # Serialize simultaneous invocations, including on an empty database.
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(747015280)")
            for username, role in (
                ("demo_admin", User.Role.ADMIN),
                ("demo_staff", User.Role.STAFF),
            ):
                account, created = User.objects.get_or_create(
                    username=username, defaults={"role": role}
                )
                if account.role != role or not account.is_active:
                    raise CommandError(
                        f"Akun {username} sudah ada dengan peran atau status berbeda."
                    )
                if created:
                    password = secrets.token_urlsafe(18)
                    account.set_password(password)
                    account.save(update_fields=["password", "updated_at"])
                    credentials.append((username, password))
                if role == User.Role.STAFF:
                    staff = account

            supplier, _ = Supplier.objects.get_or_create(name="Demo · Koperasi Rasa")
            for sku, name, group, unit, cost, price, received, issued in PRODUCTS:
                category, _ = Category.objects.get_or_create(name=group)
                product, created = Product.objects.get_or_create(
                    sku=sku,
                    defaults={
                        "name": name,
                        "category": category,
                        "supplier": supplier,
                        "unit": unit,
                        "cost_price": cost,
                        "sell_price": price,
                    },
                )
                if created:
                    for kind, quantity in (
                        (StockMovement.Type.IN, received),
                        (StockMovement.Type.OUT, issued),
                    ):
                        record_movement(
                            product_id=product.pk,
                            movement_type=kind,
                            quantity=quantity,
                            actor=staff,
                            reference=f"{sku}-{kind}",
                            note="Transaksi contoh.",
                        )
                    added += 1

        self.stdout.write(f"Produk demo baru: {added}. Transaksi baru: {2 * added}.")
        for username, password in credentials:
            self.stdout.write(f"{username}: {password}")
