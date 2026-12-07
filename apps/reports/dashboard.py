from datetime import date, datetime, time, timedelta

from django.db.models import Count, F, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.inventory.models import Product, StockMovement


def dashboard_data(today: date) -> dict:
    active = Product.objects.filter(is_active=True)
    metrics = active.aggregate(
        product_count=Count("pk"),
        low_count=Count("pk", filter=Q(stock__lte=F("min_stock"))),
        stock_value=Sum(F("cost_price") * F("stock"), default=0),
    )
    start = today - timedelta(days=29)
    zone = timezone.get_current_timezone()
    movements = StockMovement.objects.filter(
        created_at__gte=datetime.combine(start, time.min, tzinfo=zone),
        created_at__lt=datetime.combine(
            today + timedelta(days=1), time.min, tzinfo=zone
        ),
    )
    daily = {
        row["day"]: row
        for row in movements.annotate(day=TruncDate("created_at", tzinfo=zone))
        .values("day")
        .annotate(
            incoming=Count("id", filter=Q(movement_type=StockMovement.Type.IN)),
            outgoing=Count("id", filter=Q(movement_type=StockMovement.Type.OUT)),
            adjustment=Count(
                "id", filter=Q(movement_type=StockMovement.Type.ADJUSTMENT)
            ),
        )
    }
    series = []
    for offset in range(30):
        day = start + timedelta(days=offset)
        point = daily.get(
            day, {"day": day, "incoming": 0, "outgoing": 0, "adjustment": 0}
        )
        point["total"] = point["incoming"] + point["outgoing"] + point["adjustment"]
        series.append(point)
    leaders = (
        movements.values("product_id", "product__name", "product__sku")
        .annotate(transactions=Count("pk"))
        .order_by("-transactions", "product__sku", "product_id")[:5]
    )
    return {
        **metrics,
        "start": start,
        "today": today,
        "series": series,
        "leaders": leaders,
        "peak": max(p["total"] for p in series),
        "transactions": sum(p["total"] for p in series),
    }
