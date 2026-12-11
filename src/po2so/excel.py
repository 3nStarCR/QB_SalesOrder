"""Escritura del Excel para importar Sales Orders con SaasAnt Transactions.

Columnas provisionales: validar contra una plantilla real de SaasAnt antes de producción.
"""

from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from po2so.mapping import MappedOrder
from po2so.models import Issue

IMPORT_SHEET = "Importar SaasAnt"
REVIEW_SHEET = "Revisión"
IMPORT_HEADERS = [
    "Order No", "Customer", "Order Date", "PO No", "Ship Date (ref.)", "Terms",
    "Ship To Line1", "Ship To Line2", "Ship To Line3", "Ship To City/Country",
    "Product/Service", "Description", "Qty", "Rate", "Amount", "Inventory Site", "Memo",
]
REVIEW_HEADERS = ["PO", "Cliente", "Líneas", "Total PO", "Suma líneas", "Estado", "Alertas"]
DATE_FMT = "mm/dd/yyyy"
MONEY_FMT = "#,##0.00"
QTY_FMT = "#,##0.####"
QB_REF_MAX = 11  # largo máximo del RefNumber de un Sales Order en QB Desktop


def ship_to_columns(lines: list[str]) -> list[str | None]:
    """Reparte la dirección en Line1..Line3 + City/Country (última línea)."""
    clean = [s.strip() for s in lines if s and s.strip()]
    if not clean:
        return [None] * 4
    if len(clean) == 1:
        return [clean[0], None, None, None]
    *body, last = clean
    if len(body) > 3:
        body = body[:2] + [", ".join(body[2:])]
    body += [None] * (3 - len(body))
    return [*body, last]


def is_importable(order: MappedOrder, issues: list[Issue]) -> bool:
    return not any(i.level == "error" for i in [*order.issues, *issues])


def _alert_text(issues: list[Issue]) -> str:
    out = []
    for i in issues:
        where = f" (línea {i.line_no})" if i.line_no is not None else ""
        out.append(f"[{i.level.upper()} {i.code}]{where} {i.message}")
    return "\n".join(out)


def _style_header(ws, headers: list[str]) -> None:
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
    ws.freeze_panes = "A2"


def write_workbook(
    orders: list[tuple[MappedOrder, list[Issue]]],
    path: Path,
    failures: list[tuple[str, str]] | None = None,
) -> None:
    """orders: (pedido mapeado, issues de validación). failures: (archivo, motivo) de PDF no leídos."""
    wb = Workbook()
    imp = wb.active
    imp.title = IMPORT_SHEET
    _style_header(imp, IMPORT_HEADERS)
    rev = wb.create_sheet(REVIEW_SHEET)
    _style_header(rev, REVIEW_HEADERS)

    for order, issues in orders:
        po = order.po
        all_issues = [*order.issues, *issues]
        ok = is_importable(order, issues)
        order_no: str | None = po.po_number.strip()
        if len(order_no) > QB_REF_MAX:
            order_no = None
            all_issues.append(
                Issue(
                    level="warning",
                    code="ORDER_NO_LENGTH",
                    message=f"PO {po.po_number} supera {QB_REF_MAX} caracteres: Order No vacío (QB numera)",
                )
            )
        lines_sum = sum((ln.amount for ln in po.lines), Decimal("0"))
        rev.append(
            [po.po_number, order.qb_customer or po.customer_name, len(po.lines), po.total, lines_sum,
             "OK" if ok else "REVISAR", _alert_text(all_issues) or None]
        )
        if not ok:
            continue
        dates = [ln.required_date for ln in po.lines if ln.required_date]
        ship_date = min(dates) if dates else None
        ship = ship_to_columns(po.ship_to)
        for ml in order.lines:
            ln = ml.source
            imp.append(
                [order_no, order.qb_customer, po.po_date, po.po_number, ship_date, po.terms,
                 *ship, ml.qb_item, ln.description, ln.qty, ln.unit_price, ln.amount, None, ml.memo]
            )

    for name, reason in failures or []:
        rev.append([name, None, None, None, None, "REVISAR", f"[ERROR EXTRACTION] {reason}"])

    for row in imp.iter_rows(min_row=2):
        row[2].number_format = DATE_FMT
        row[4].number_format = DATE_FMT
        row[12].number_format = QTY_FMT
        row[13].number_format = MONEY_FMT
        row[14].number_format = MONEY_FMT
    for row in rev.iter_rows(min_row=2):
        row[3].number_format = MONEY_FMT
        row[4].number_format = MONEY_FMT
        if row[5].value == "REVISAR":
            row[5].font = Font(bold=True, color="C00000")

    for ws, widths in ((imp, [16, 28, 12, 14, 14, 18, 30, 30, 30, 20, 20, 40, 8, 10, 12, 14, 40]),
                       (rev, [16, 28, 8, 14, 14, 10, 80])):
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
