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
