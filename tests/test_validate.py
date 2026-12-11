from decimal import Decimal

from conftest import make_po
from po2so.mapping import load_maps, map_order
from po2so.validate import record_processed, validate


def _mapped(po, data_dir):
    return map_order(po, load_maps(data_dir))


def test_total_mismatch(data_dir, tmp_path):
    po = make_po("The Amoury Company, Ltd.", [(None, "POSCD350", "20", "30.00")])
    po.total = Decimal("680.00")
    issues = validate(_mapped(po, data_dir), tmp_path / "log.csv")
    assert [(i.level, i.code) for i in issues] == [("error", "TOTAL_MISMATCH")]


def test_line_amount_mismatch(data_dir, tmp_path):
    po = make_po("The Amoury Company, Ltd.", [(None, "POSCD350", "20", "34.00")])
    po.lines[0].amount = Decimal("700.00")
    po.total = Decimal("700.00")
    issues = validate(_mapped(po, data_dir), tmp_path / "log.csv")
    assert [(i.level, i.code, i.line_no) for i in issues] == [("error", "LINE_AMOUNT", 10)]


def test_line_amount_within_tolerance(data_dir, tmp_path):
    po = make_po("The Amoury Company, Ltd.", [(None, "X", "3", "0.333")])
    po.lines[0].amount = Decimal("1.00")
    po.total = Decimal("1.00")
    assert validate(_mapped(po, data_dir), tmp_path / "log.csv") == []


def test_duplicate_po_flagged(amoury_po, data_dir, tmp_path):
    log = tmp_path / "log.csv"
    order = _mapped(amoury_po, data_dir)
    assert validate(order, log) == []
    record_processed(order, log)
    issues = validate(order, log)
    assert [(i.level, i.code) for i in issues] == [("error", "DUPLICATE_PO")]


def test_same_po_number_other_customer_not_duplicate(amoury_po, data_dir, tmp_path):
    log = tmp_path / "log.csv"
    record_processed(_mapped(amoury_po, data_dir), log)
    other = amoury_po.model_copy(update={"customer_name": "INGRAM MICRO S.A.C."})
    assert validate(_mapped(other, data_dir), log) == []


def test_no_lines_flagged(amoury_po, data_dir, tmp_path):
    po = amoury_po.model_copy(update={"lines": [], "total": Decimal("0")})
    issues = validate(_mapped(po, data_dir), tmp_path / "log.csv")
    assert [i.code for i in issues] == ["NO_LINES"]


def test_valid_po_ok(amoury_po, data_dir, tmp_path):
    assert validate(_mapped(amoury_po, data_dir), tmp_path / "log.csv") == []


def test_non_usd_currency_flagged(amoury_po, data_dir, tmp_path):
    po = amoury_po.model_copy(update={"currency": "CLP"})
    issues = validate(_mapped(po, data_dir), tmp_path / "log.csv")
    assert [(i.level, i.code) for i in issues] == [("error", "CURRENCY")]


def test_usd_variants_ok(amoury_po, data_dir, tmp_path):
    for cur in ("usd", "US$", "US Dollar"):
        po = amoury_po.model_copy(update={"currency": cur})
        assert validate(_mapped(po, data_dir), tmp_path / "log.csv") == [], cur
