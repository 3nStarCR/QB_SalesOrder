import csv
import shutil

import openpyxl
import pytest
from typer.testing import CliRunner

from conftest import FIXTURE_NAMES, FIXTURES, load_expected
from po2so import cli
from po2so.extract import ExtractionError

runner = CliRunner()


@pytest.fixture
def pdfs(tmp_path):
    out = []
    for n in FIXTURE_NAMES:
        p = tmp_path / f"{n}.pdf"
        shutil.copy(FIXTURES / f"{n}.pdf", p)
        out.append(p)
    return out


@pytest.fixture
def fake_extract(monkeypatch):
    def _fake(pdf_path, client, model=None):
        if "bad" in pdf_path.name:
            raise ExtractionError(pdf_path, "PDF sin contenido legible")
        return load_expected(pdf_path.stem)

    monkeypatch.setattr(cli, "extract_po", _fake)
    monkeypatch.setattr(cli, "make_client", lambda: None)


def _run(pdfs, tmp_path, data_dir):
    out, log = tmp_path / "out.xlsx", tmp_path / "log.csv"
    args = ["convert", *map(str, pdfs), "--out", str(out), "--data", str(data_dir), "--log", str(log)]
    return runner.invoke(cli.app, args), out, log


def test_batch_end_to_end(pdfs, tmp_path, data_dir, fake_extract):
    res, out, log = _run(pdfs, tmp_path, data_dir)
    assert res.exit_code == 0, res.output
    wb = openpyxl.load_workbook(out)
    assert wb["Importar SaasAnt"].max_row - 1 == 35
    estados = [r[5] for r in wb["Revisión"].iter_rows(min_row=2, values_only=True)]
    assert estados == ["OK", "OK", "OK"]
    with log.open() as f:
        logged = {r["po_number"] for r in csv.DictReader(f)}
    assert logged == {"4508431160", "023577", "PC-00084510"}


def test_batch_continues_on_bad_pdf(pdfs, tmp_path, data_dir, fake_extract):
    bad = tmp_path / "bad_scan.pdf"
    bad.write_bytes(b"%PDF-1.4")
    res, out, log = _run([pdfs[1], bad, pdfs[2]], tmp_path, data_dir)
    assert res.exit_code == 0, res.output
    wb = openpyxl.load_workbook(out)
    assert wb["Importar SaasAnt"].max_row - 1 == 2
    rows = list(wb["Revisión"].iter_rows(min_row=2, values_only=True))
    failed = [r for r in rows if r[0] == "bad_scan.pdf"]
    assert failed and failed[0][5] == "REVISAR" and "legible" in failed[0][6]
    with log.open() as f:
        assert len(list(csv.DictReader(f))) == 2


def test_second_run_flags_duplicates_and_exits_1(pdfs, tmp_path, data_dir, fake_extract):
    _run(pdfs[1:2], tmp_path, data_dir)
    res, out, _ = _run(pdfs[1:2], tmp_path, data_dir)
    assert res.exit_code == 1
    wb = openpyxl.load_workbook(out)
    assert wb["Importar SaasAnt"].max_row == 1
    row = next(wb["Revisión"].iter_rows(min_row=2, values_only=True))
    assert row[5] == "REVISAR" and "DUPLICATE_PO" in row[6]


def test_same_po_twice_in_one_batch(pdfs, tmp_path, data_dir, fake_extract):
    copy = tmp_path / "copia" / pdfs[1].name
    copy.parent.mkdir()
    shutil.copy(pdfs[1], copy)
    res, out, log = _run([pdfs[1], copy], tmp_path, data_dir)
    wb = openpyxl.load_workbook(out)
    assert wb["Importar SaasAnt"].max_row - 1 == 1
    assert [r[5] for r in wb["Revisión"].iter_rows(min_row=2, values_only=True)] == ["OK", "REVISAR"]
    with log.open() as f:
        assert len(list(csv.DictReader(f))) == 1


def test_unexpected_error_does_not_stop_batch(pdfs, tmp_path, data_dir, monkeypatch):
    def _fake(pdf_path, client, model=None):
        if "amoury" in pdf_path.name:
            raise TypeError("Could not resolve authentication method")
        return load_expected(pdf_path.stem)

    monkeypatch.setattr(cli, "extract_po", _fake)
    monkeypatch.setattr(cli, "make_client", lambda: None)
    res, out, _ = _run(pdfs, tmp_path, data_dir)
    assert res.exit_code == 0, res.output
    rows = list(openpyxl.load_workbook(out)["Revisión"].iter_rows(min_row=2, values_only=True))
    assert [r[5] for r in rows] == ["OK", "OK", "REVISAR"]
    assert "authentication" in rows[2][6]


def test_reprocess_flag_skips_log_check(pdfs, tmp_path, data_dir, fake_extract):
    _run(pdfs[1:2], tmp_path, data_dir)
    out, log = tmp_path / "out.xlsx", tmp_path / "log.csv"
    args = ["convert", str(pdfs[1]), "--out", str(out), "--data", str(data_dir), "--log", str(log), "--reprocess"]
    res = runner.invoke(cli.app, args)
    assert res.exit_code == 0, res.output
    assert openpyxl.load_workbook(out)["Importar SaasAnt"].max_row == 2
