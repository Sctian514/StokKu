from io import StringIO

import pytest
from django.core.management import call_command

from apps.accounts.models import User
from apps.inventory.models import Product, StockMovement
from apps.inventory.services import record_movement


@pytest.mark.django_db
def test_demo_can_be_repeated_after_real_activity():
    output = StringIO()
    call_command("seed_demo", stdout=output)
    assert Product.objects.count() == 6 and StockMovement.objects.count() == 12
    for username, role in (("demo_admin", "ADMIN"), ("demo_staff", "STAFF")):
        user = User.objects.get(username=username)
        password = output.getvalue().split(f"{username}: ")[1].splitlines()[0]
        assert user.role == role and user.check_password(password)
    product = Product.objects.get(sku="DEMO-KOP")
    assert product.stock == 24
    staff = User.objects.get(username="demo_staff")
    record_movement(product_id=product.pk, movement_type="OUT", quantity=1, actor=staff)
    repeated = StringIO()
    call_command("seed_demo", stdout=repeated)
    assert "demo_staff:" not in repeated.getvalue()
    product.refresh_from_db()
    staff.refresh_from_db()
    assert product.stock == 23 and StockMovement.objects.count() == 13
    assert staff.check_password(password)
