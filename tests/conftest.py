from datetime import date
from decimal import Decimal

import pytest

from po2so.models import POLine, PurchaseOrder


@pytest.fixture
def amoury_po() -> PurchaseOrder:
    return PurchaseOrder(
        po_number="023577",
        customer_name="The Amoury Company, Ltd.",
        po_date=date(2026, 12, 9),
        terms="Net 30",
        ship_to=[
            "MRA MLB THE AMOURY COMPANY LTD.",
            "C/O LASER INTERNATIONAL FREIGHT TRANSPORT",
            "9601 NW 112 AVENUE",
            "MEDLEY, 33178",
            "USA",
        ],
        bill_to=["The Amoury Company, Ltd.", "P.O. Box N-8315", "Nassau, Bahamas"],
        currency="USD",
        lines=[
            POLine(
                line_no=1,
                customer_item="AD-POSCD350",
                supplier_item="POSCD350",
                description="3NSTAR CASH DRAWER ELECTRONIC REMOVAL TRAY",
                qty=Decimal("20"),
                unit_price=Decimal("34.00"),
                amount=Decimal("680.00"),
                required_date=None,
            )
        ],
        total=Decimal("680.00"),
        notes=None,
    )


def make_po(customer: str, items: list[tuple[str | None, str, str, str]], po_number: str = "X1") -> PurchaseOrder:
    """items: (customer_item, supplier_item, qty, unit_price)."""
    lines = [
        POLine(
            line_no=(i + 1) * 10,
            customer_item=ci,
            supplier_item=si,
            description=f"desc {si}",
            qty=Decimal(q),
            unit_price=Decimal(p),
            amount=Decimal(q) * Decimal(p),
        )
        for i, (ci, si, q, p) in enumerate(items)
    ]
    return PurchaseOrder(
        po_number=po_number,
        customer_name=customer,
        po_date=date(2026, 12, 10),
        ship_to=["FORWARDER", "MIAMI"],
        lines=lines,
        total=sum((ln.amount for ln in lines), Decimal("0")),
    )


@pytest.fixture
def data_dir():
    from pathlib import Path

    return Path(__file__).resolve().parent.parent / "data"


FIXTURES = __import__("pathlib").Path(__file__).resolve().parent / "fixtures"
FIXTURE_NAMES = ("ingram_4508431160", "amoury_023577", "nexsys_PC-00084510")


def load_expected(name: str) -> PurchaseOrder:
    return PurchaseOrder.model_validate_json((FIXTURES / f"{name}.expected.json").read_text(encoding="utf-8"))
