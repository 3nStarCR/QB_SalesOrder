from decimal import Decimal

import openpyxl

from conftest import load_expected
from po2so.excel import IMPORT_HEADERS, write_workbook
from po2so.mapping import load_maps, map_order
from po2so.models import Issue

HEADERS = [
    "Order No", "Customer", "Order Date", "PO No", "Ship Date (ref.)", "Terms",
    "Ship To Line1", "Ship To Line2", "Ship To Line3", "Ship To City/Country",
    "Product/Service", "Description", "Qty", "Rate", "Amount", "Inventory Site", "Memo",
]


def _orders(data_dir, *names):
    maps = load_maps(data_dir)
    return [(map_order(load_expected(n), maps), []) for n in names]


def _write(tmp_path, orders):
    out = tmp_path / "out.xlsx"
    write_workbook(orders, out)
    return openpyxl.load_workbook(out)


def test_headers_exact(data_dir, tmp_path):
    wb = _write(tmp_path, _orders(data_dir, "amoury_023577"))
    ws = wb["Importar SaasAnt"]
    assert IMPORT_HEADERS == HEADERS
    assert [c.value for c in ws[1]] == HEADERS


def test_one_row_per_line(data_dir, tmp_path):
    wb = _write(tmp_path, _orders(data_dir, "ingram_4508431160", "amoury_023577"))
    ws = wb["Importar SaasAnt"]
    assert ws.max_row - 1 == 34
    first = {h: c.value for h, c in zip(HEADERS, ws[2])}
    assert first["Order No"] == "4508431160"
    assert first["Customer"] == "INGRAM MICRO S.A.C."
    assert first["Product/Service"] == "SC050"
    assert first["Qty"] == 400 and first["Rate"] == 16 and first["Amount"] == 6400
    assert "5256729" in first["Memo"]
    assert ws.cell(row=2, column=3).number_format == "mm/dd/yyyy"
    assert ws.cell(row=2, column=15).number_format == "#,##0.00"
    rev = wb["Revisión"]
    assert [c.value for c in rev[1]] == ["PO", "Cliente", "Líneas", "Total PO", "Suma líneas", "Estado", "Alertas"]
    assert [r[5] for r in rev.iter_rows(min_row=2, values_only=True)] == ["OK", "OK"]


def test_errors_excluded_from_import(data_dir, tmp_path):
    [(order, _)] = _orders(data_dir, "amoury_023577")
    issues = [Issue(level="error", code="TOTAL_MISMATCH", message="no cuadra")]
    wb = _write(tmp_path, [(order, issues)])
    assert wb["Importar SaasAnt"].max_row == 1
    row = next(wb["Revisión"].iter_rows(min_row=2, values_only=True))
    assert row[5] == "REVISAR"
    assert "TOTAL_MISMATCH" in row[6]


def test_mapping_errors_also_excluded(data_dir, tmp_path):
    [(order, _)] = _orders(data_dir, "amoury_023577")
    order.qb_customer = None
    order.issues.append(Issue(level="error", code="UNMAPPED_CUSTOMER", message="x"))
    wb = _write(tmp_path, [(order, [])])
    assert wb["Importar SaasAnt"].max_row == 1
    assert next(wb["Revisión"].iter_rows(min_row=2, values_only=True))[5] == "REVISAR"


def test_warnings_still_imported(data_dir, tmp_path):
    [(order, _)] = _orders(data_dir, "amoury_023577")
    wb = _write(tmp_path, [(order, [Issue(level="warning", code="W", message="ojo")])])
    assert wb["Importar SaasAnt"].max_row == 2
    row = next(wb["Revisión"].iter_rows(min_row=2, values_only=True))
    assert row[5] == "OK" and "ojo" in row[6]


def test_inventory_site_blank(data_dir, tmp_path):
    wb = _write(tmp_path, _orders(data_dir, "ingram_4508431160", "nexsys_PC-00084510"))
    ws = wb["Importar SaasAnt"]
    col = HEADERS.index("Inventory Site") + 1
    assert all(ws.cell(row=r, column=col).value is None for r in range(2, ws.max_row + 1))


def test_ship_to_and_alias(data_dir, tmp_path):
    wb = _write(tmp_path, _orders(data_dir, "amoury_023577", "nexsys_PC-00084510"))
    ws = wb["Importar SaasAnt"]
    a = {h: c.value for h, c in zip(HEADERS, ws[2])}
    n = {h: c.value for h, c in zip(HEADERS, ws[3])}
    assert a["Ship To Line1"] == "MRA MLB THE AMOURY COMPANY LTD."
    assert a["Ship To Line3"] == "9601 NW 112 AVENUE, MEDLEY, 33178"
    assert a["Ship To City/Country"] == "USA"
    assert a["Ship Date (ref.)"] is None
    assert n["Product/Service"] == "EW3P"
    assert Decimal(str(n["Rate"])) == Decimal("72")
    assert n["Ship To City/Country"] == "Doral FL 33126"


def test_order_no_fits_qb_limit(data_dir, tmp_path):
    wb = _write(tmp_path, _orders(data_dir, "ingram_4508431160", "amoury_023577", "nexsys_PC-00084510"))
    ws = wb["Importar SaasAnt"]
    nums = {ws.cell(row=r, column=1).value for r in range(2, ws.max_row + 1)}
    assert nums == {"4508431160", "023577", "PC-00084510"}
    assert all(len(n) <= 11 for n in nums)


def test_long_po_number_leaves_order_no_blank_with_warning(data_dir, tmp_path):
    [(order, _)] = _orders(data_dir, "amoury_023577")
    order.po.po_number = "PO-2026-0001234"
    wb = _write(tmp_path, [(order, [])])
    ws = wb["Importar SaasAnt"]
    assert ws.cell(row=2, column=1).value is None
    assert ws.cell(row=2, column=4).value == "PO-2026-0001234"
    row = next(wb["Revisión"].iter_rows(min_row=2, values_only=True))
    assert row[5] == "OK" and "ORDER_NO_LENGTH" in row[6]


def test_terms_left_blank_for_qb_customer_default(data_dir, tmp_path):
    wb = _write(tmp_path, _orders(data_dir, "ingram_4508431160", "amoury_023577"))
    ws = wb["Importar SaasAnt"]
    col = HEADERS.index("Terms") + 1
    assert all(ws.cell(row=r, column=col).value is None for r in range(2, ws.max_row + 1))
