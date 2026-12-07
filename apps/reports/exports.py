from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime
from decimal import Decimal
from tempfile import SpooledTemporaryFile
from typing import BinaryIO

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from apps.inventory.models import Product, StockMovement

CellValue = str | int | Decimal | datetime | None
MONEY = '"Rp" #,##0.00'


def stock_rows(products: Iterable[Product]) -> Iterator[tuple]:
    for p in products:
        yield (
            p.sku,
            p.name,
            p.category.name,
            p.supplier.name if p.supplier else None,
            p.unit,
            p.stock,
            p.min_stock,
            p.cost_price,
            p.sell_price,
            p.stock * p.cost_price,
            "Aktif" if p.is_active else "Diarsipkan",
        )


def movement_rows(movements: Iterable[StockMovement]) -> Iterator[tuple]:
    for m in movements:
        yield (
            timezone.localtime(m.created_at).replace(tzinfo=None),
            m.product.sku,
            m.product.name,
            m.get_movement_type_display(),
            m.quantity,
            m.stock_before,
            m.stock_after,
            m.reference,
            m.note,
            m.created_by.username,
        )


STOCK_COLUMNS = (
    ("SKU", 20),
    ("Produk", 32),
    ("Kategori", 24),
    ("Pemasok", 30),
    ("Satuan", 12),
    ("Stok", 14),
    ("Batas minimum", 18),
    ("Harga beli", 23),
    ("Harga jual", 23),
    ("Nilai stok", 26),
    ("Status", 16),
)
MOVEMENT_COLUMNS = (
    ("Waktu (WIB)", 22),
    ("SKU", 20),
    ("Produk", 32),
    ("Jenis", 18),
    ("Jumlah", 15),
    ("Saldo awal", 16),
    ("Saldo akhir", 16),
    ("Referensi", 25),
    ("Catatan", 42),
    ("Pencatat", 22),
)


def workbook_file(
    title: str, columns: Sequence[tuple[str, int]], rows: Iterable[Sequence[CellValue]]
) -> BinaryIO:
    book = Workbook(write_only=True)
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="173829")

    def new_sheet():
        sheet = book.create_sheet(
            title if not book.worksheets else f"{title} {len(book.worksheets) + 1}"
        )
        sheet.freeze_panes = "A2"
        labels = []
        for i, (label, width) in enumerate(columns, 1):
            sheet.column_dimensions[get_column_letter(i)].width = width
            cell = WriteOnlyCell(sheet, value=label)
            cell.font = header_font
            cell.fill = header_fill
            labels.append(cell)
        sheet.append(labels)
        return sheet

    sheet = new_sheet()
    last_col = get_column_letter(len(columns))
    row_number = 1
    for row in rows:
        if row_number == 1_048_576:
            sheet.auto_filter.ref = f"A1:{last_col}{row_number}"
            sheet = new_sheet()
            row_number = 1
        cells = []
        for value in row:
            if isinstance(value, str):
                cell = WriteOnlyCell(sheet, value=ILLEGAL_CHARACTERS_RE.sub("", value))
                cell.data_type = "s"
            else:
                cell = WriteOnlyCell(sheet, value=value)
                if isinstance(value, Decimal):
                    cell.number_format = MONEY
                elif isinstance(value, datetime):
                    cell.number_format = "dd/mm/yyyy hh:mm"
            cells.append(cell)
        sheet.append(cells)
        row_number += 1
    sheet.auto_filter.ref = f"A1:{last_col}{row_number}"
    # FileResponse owns this handle and closes it after sending the download.
    output = SpooledTemporaryFile(max_size=4 * 1024 * 1024)  # noqa: SIM115
    try:
        book.save(output)
        output.seek(0)
        return output
    except Exception:
        output.close()
        raise
