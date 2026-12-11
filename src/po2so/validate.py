"""Chequeos de consistencia del PO y control de duplicados."""

import csv
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from po2so.mapping import MappedOrder, norm_name
from po2so.models import Issue

TOLERANCE = Decimal("0.01")
LOG_FIELDS = ["qb_customer", "po_number", "processed_at"]
USD_NAMES = {"USD", "US$", "$", "USDOLLAR", "USDOLLARS"}


def _customer_key(order: MappedOrder) -> str:
    return norm_name(order.qb_customer or order.po.customer_name)


def _already_processed(order: MappedOrder, log: Path | None) -> str | None:
    if log is None or not log.exists():
        return None
    key = (_customer_key(order), order.po.po_number.strip())
    with log.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if (norm_name(r["qb_customer"]), r["po_number"].strip()) == key:
                return r["processed_at"]
    return None


def validate(order: MappedOrder, processed_log: Path | None) -> list[Issue]:
    """processed_log=None omite el control de duplicados contra corridas anteriores."""
    po = order.po
    issues: list[Issue] = []
    if re.sub(r"[^A-Z$]", "", (po.currency or "").upper()) not in USD_NAMES:
        issues.append(
            Issue(level="error", code="CURRENCY", message=f"Moneda '{po.currency}' distinta de USD")
        )
    if not po.lines:
        issues.append(Issue(level="error", code="NO_LINES", message="El PO no tiene líneas"))
    for ln in po.lines:
        expected = ln.qty * ln.unit_price
        if abs(expected - ln.amount) > TOLERANCE:
            issues.append(
                Issue(
                    level="error",
                    code="LINE_AMOUNT",
                    message=f"Cant. {ln.qty} x {ln.unit_price} = {expected:.2f}, pero la línea dice {ln.amount:.2f}",
                    line_no=ln.line_no,
                )
            )
    lines_sum = sum((ln.amount for ln in po.lines), Decimal("0"))
    if po.lines and abs(lines_sum - po.total) > TOLERANCE:
        issues.append(
            Issue(
                level="error",
                code="TOTAL_MISMATCH",
                message=f"Suma de líneas {lines_sum:.2f} no cuadra con el total del PO {po.total:.2f}",
            )
        )
    when = _already_processed(order, processed_log)
    if when:
        issues.append(
            Issue(level="error", code="DUPLICATE_PO", message=f"PO {po.po_number} ya se procesó el {when}")
        )
    return issues


def record_processed(order: MappedOrder, processed_log: Path) -> None:
    new = not processed_log.exists()
    processed_log.parent.mkdir(parents=True, exist_ok=True)
    with processed_log.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        if new:
            w.writeheader()
        w.writerow(
            {
                "qb_customer": order.qb_customer or order.po.customer_name,
                "po_number": order.po.po_number.strip(),
                "processed_at": datetime.now().isoformat(timespec="seconds"),
            }
        )
