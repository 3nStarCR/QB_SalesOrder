from decimal import Decimal

from po2so.models import PurchaseOrder


def test_purchase_order_roundtrip(amoury_po):
    again = PurchaseOrder.model_validate(amoury_po.model_dump())
    assert again == amoury_po
    line = again.lines[0]
    assert isinstance(line.qty, Decimal)
    assert isinstance(line.unit_price, Decimal)
    assert isinstance(line.amount, Decimal)
    assert isinstance(again.total, Decimal)
    assert line.qty == 20 and line.unit_price == Decimal("34.00") and again.total == Decimal("680.00")


def test_roundtrip_through_json(amoury_po):
    again = PurchaseOrder.model_validate_json(amoury_po.model_dump_json())
    assert again == amoury_po
