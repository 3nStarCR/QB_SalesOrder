import json
import os
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from conftest import FIXTURES, load_expected
from po2so.extract import ExtractionError, extract_po, parse_amount


class FakeMessages:
    def __init__(self, text: str, stop_reason: str = "end_turn"):
        self.text, self.stop_reason, self.calls = text, stop_reason, []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            stop_reason=self.stop_reason, content=[SimpleNamespace(type="text", text=self.text)]
        )


def fake_client(payload) -> SimpleNamespace:
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return SimpleNamespace(messages=FakeMessages(text))


def _raw(name: str) -> dict:
    d = json.loads((FIXTURES / f"{name}.expected.json").read_text(encoding="utf-8"))
    d["unreadable_reason"] = None
    return d


def test_parses_tool_output():
    client = fake_client(_raw("amoury_023577"))
    po = extract_po(FIXTURES / "amoury_023577.pdf", client)
    assert po == load_expected("amoury_023577")
    kw = client.messages.calls[0]
    assert kw["model"] == "claude-sonnet-5-5"
    doc = kw["messages"][0]["content"][0]
    assert doc["type"] == "document" and doc["source"]["media_type"] == "application/pdf"
    assert kw["output_config"]["format"]["type"] == "json_schema"


def test_amounts_normalized_from_raw_strings():
    raw = _raw("nexsys_PC-00084510")
    raw["lines"][0].update(unit_price="7 2,00", amount="$ 144,00")
    raw["total"] = "144,00"
    po = extract_po(FIXTURES / "nexsys_PC-00084510.pdf", fake_client(raw))
    assert po.lines[0].unit_price == Decimal("72.00")
    assert po.total == Decimal("144.00")


@pytest.mark.parametrize(
    "s,expected",
    [("72,00", "72.00"), ("1,086.00", "1086.00"), ("143,434.00", "143434.00"), ("$ 7 2,00", "72.00"),
     ("1.086,50", "1086.50"), ("680", "680"), ("1,397", "1397"), ("$34.00", "34.00")],
)
def test_parse_amount(s, expected):
    assert parse_amount(s) == Decimal(expected)


def test_invalid_output_raises():
    with pytest.raises(ExtractionError):
        extract_po(FIXTURES / "amoury_023577.pdf", fake_client({"po_number": "1"}))
    with pytest.raises(ExtractionError):
        extract_po(FIXTURES / "amoury_023577.pdf", fake_client("no es json"))


def test_unreadable_reported_by_model_raises():
    raw = _raw("amoury_023577")
    raw["unreadable_reason"] = "PDF escaneado ilegible"
    with pytest.raises(ExtractionError, match="ilegible"):
        extract_po(FIXTURES / "amoury_023577.pdf", fake_client(raw))


def test_refusal_raises():
    client = fake_client(_raw("amoury_023577"))
    client.messages.stop_reason = "refusal"
    with pytest.raises(ExtractionError):
        extract_po(FIXTURES / "amoury_023577.pdf", client)


def test_not_a_pdf_raises(tmp_path):
    bad = tmp_path / "x.pdf"
    bad.write_bytes(b"hola")
    client = fake_client(_raw("amoury_023577"))
    with pytest.raises(ExtractionError, match="PDF"):
        extract_po(bad, client)
    assert client.messages.calls == []


# --- En vivo: requieren ANTHROPIC_API_KEY -------------------------------------------------

live = pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="sin ANTHROPIC_API_KEY")


@pytest.fixture(scope="module")
def real_client():
    import anthropic

    return anthropic.Anthropic()


def _check_against_expected(po, name):
    exp = load_expected(name)
    assert po.po_number == exp.po_number
    assert po.total == exp.total
    assert [(ln.supplier_item, ln.qty, ln.unit_price, ln.amount) for ln in po.lines] == [
        (ln.supplier_item, ln.qty, ln.unit_price, ln.amount) for ln in exp.lines
    ]


@pytest.mark.live
@live
def test_ingram_multipage(real_client):
    po = extract_po(FIXTURES / "ingram_4508431160.pdf", real_client)
    assert len(po.lines) == 33
    assert sum(ln.qty for ln in po.lines) == 1397
    assert po.total == Decimal("143434.00")
    l150 = next(ln for ln in po.lines if ln.line_no == 150)
    assert l150.supplier_item == "P715-50W-8240W11" and l150.unit_price == Decimal("1086.00")
    _check_against_expected(po, "ingram_4508431160")


@pytest.mark.live
@live
def test_amoury(real_client):
    po = extract_po(FIXTURES / "amoury_023577.pdf", real_client)
    assert len(po.lines) == 1
    ln = po.lines[0]
    assert (ln.supplier_item, ln.qty, ln.unit_price) == ("POSCD350", 20, Decimal("34.00"))
    assert ln.customer_item == "AD-POSCD350"
    assert po.total == Decimal("680.00")


@pytest.mark.live
@live
def test_nexsys_skips_blank_rows(real_client):
    po = extract_po(FIXTURES / "nexsys_PC-00084510.pdf", real_client)
    assert len(po.lines) == 1
    assert (po.lines[0].supplier_item, po.lines[0].qty) == ("POS-EW3", 2)
    assert po.total == Decimal("144.00")


@pytest.mark.live
@live
def test_amounts_normalized(real_client):
    po = extract_po(FIXTURES / "nexsys_PC-00084510.pdf", real_client)
    assert po.lines[0].unit_price == Decimal("72.00")


def test_api_error_wrapped():
    import anthropic
    import httpx2 as httpx

    class Boom:
        def create(self, **kw):
            raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://x"))

    with pytest.raises(ExtractionError, match="API"):
        extract_po(FIXTURES / "amoury_023577.pdf", SimpleNamespace(messages=Boom()))
