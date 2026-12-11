"""CLI: convierte un lote de PO en PDF al Excel de importación de SaasAnt."""

from pathlib import Path
from typing import Annotated

import typer

from po2so.excel import is_importable, write_workbook
from po2so.extract import DEFAULT_MODEL, ExtractionError, extract_po
from po2so.mapping import MappedOrder, load_maps, map_order, norm_name
from po2so.models import Issue
from po2so.validate import record_processed, validate

app = typer.Typer(add_completion=False, help="PO de clientes en PDF -> Sales Orders para SaasAnt (QuickBooks).")


@app.callback()
def main() -> None:
    """po2so"""


def make_client():
    import anthropic

    return anthropic.Anthropic()


def _key(order: MappedOrder) -> tuple[str, str]:
    return norm_name(order.qb_customer or order.po.customer_name), order.po.po_number.strip()


@app.command()
def convert(
    pdfs: Annotated[list[Path], typer.Argument(help="Archivos PDF de los PO", exists=True, dir_okay=False)],
    out: Annotated[Path, typer.Option("--out", help="Excel de salida")] = Path("sales_orders.xlsx"),
    data: Annotated[Path, typer.Option("--data", help="Carpeta con customers.csv e item_aliases.csv")] = Path("data"),
    log: Annotated[Path, typer.Option("--log", help="CSV de PO ya procesados")] = Path("data/processed.csv"),
    model: Annotated[str, typer.Option("--model", help="Modelo de Claude")] = DEFAULT_MODEL,
    reprocess: Annotated[
        bool, typer.Option("--reprocess", help="No rechazar PO ya anotados en el log (regenerar un Excel)")
    ] = False,
) -> None:
    maps = load_maps(data)
    client = make_client()
    orders: list[tuple[MappedOrder, list[Issue]]] = []
    failures: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    for pdf in pdfs:
        try:
            po = extract_po(pdf, client, model=model)
        except ExtractionError as e:
            failures.append((pdf.name, e.reason))
            typer.echo(f"ERROR   {pdf.name}: {e.reason}", err=True)
            continue
        except Exception as e:  # noqa: BLE001 - un archivo no debe tumbar el lote
            reason = f"error inesperado ({type(e).__name__}): {e}"
            failures.append((pdf.name, reason))
            typer.echo(f"ERROR   {pdf.name}: {reason}", err=True)
            continue
        order = map_order(po, maps)
        issues = validate(order, None if reprocess else log)
        if _key(order) in seen:
            issues.append(
                Issue(level="error", code="DUPLICATE_PO", message=f"PO {po.po_number} repetido en este lote")
            )
        ok = is_importable(order, issues)
        if ok:
            seen.add(_key(order))
        orders.append((order, issues))
        typer.echo(f"{'OK' if ok else 'REVISAR':<7} {pdf.name}: PO {po.po_number}, {len(po.lines)} líneas")

    write_workbook(orders, out, failures=failures)
    imported = [o for o, iss in orders if is_importable(o, iss)]
    for order in imported:
        record_processed(order, log)
    typer.echo(f"\n{len(imported)} de {len(pdfs)} PO listos para importar -> {out}")
    raise typer.Exit(code=0 if imported else 1)


if __name__ == "__main__":
    app()
