from conftest import make_po
from po2so.mapping import load_maps, map_order


def test_alias_applied(data_dir):
    po = make_po("NEXSYS DE CHILE SPA", [(None, "POS-EW3", "2", "72.00")])
    m = map_order(po, load_maps(data_dir))
    assert m.qb_customer == "Nexsys de Chile SPA"
    assert m.lines[0].qb_item == "EW3P"
    assert "POS-EW3" in m.lines[0].memo
    assert m.issues == []


def test_supplier_item_passthrough(data_dir):
    po = make_po("INGRAM MICRO S.A.C.", [("5256729", "SC050", "400", "16.00")])
    m = map_order(po, load_maps(data_dir))
    assert m.qb_customer == "INGRAM MICRO S.A.C."
    assert m.site_profile == "FTZ_FIRST"
    assert m.lines[0].qb_item == "SC050"
    assert "5256729" in m.lines[0].memo


def test_customer_name_normalized(data_dir):
    po = make_po("THE AMOURY  COMPANY, LTD.", [("AD-POSCD350", "POSCD350", "20", "34.00")])
    m = map_order(po, load_maps(data_dir))
    assert m.qb_customer == "The Amoury Company, Ltd."


def test_unknown_customer_flagged(data_dir):
    po = make_po("ACME DESCONOCIDA", [(None, "SC050", "1", "16.00")])
    m = map_order(po, load_maps(data_dir))
    assert m.qb_customer is None
    assert m.site_profile is None
    assert [(i.level, i.code) for i in m.issues] == [("error", "UNMAPPED_CUSTOMER")]


def test_alias_only_for_its_customer(data_dir):
    po = make_po("INGRAM MICRO S.A.C.", [(None, "POS-EW3", "1", "72.00")])
    m = map_order(po, load_maps(data_dir))
    assert m.lines[0].qb_item == "POS-EW3"


def test_unknown_item_flagged_when_item_list_present(data_dir, tmp_path):
    import shutil

    for f in ("customers.csv", "item_aliases.csv"):
        shutil.copy(data_dir / f, tmp_path / f)
    (tmp_path / "qb_items.csv").write_text("qb_item\nSC050\nEW3P\n")
    po = make_po("INGRAM MICRO S.A.C.", [(None, "SC050", "1", "16.00"), (None, "SC999", "1", "5.00")])
    m = map_order(po, load_maps(tmp_path))
    assert m.lines[0].qb_item == "SC050"
    assert m.lines[1].qb_item is None
    assert [(i.code, i.line_no) for i in m.issues] == [("UNKNOWN_ITEM", 20)]


def test_blank_supplier_item_flagged(data_dir):
    po = make_po("INGRAM MICRO S.A.C.", [("5256729", "  ", "1", "16.00")])
    m = map_order(po, load_maps(data_dir))
    assert m.lines[0].qb_item is None
    assert [(i.level, i.code) for i in m.issues] == [("error", "MISSING_ITEM")]
