"""Extracción del PO desde el PDF con Claude (salida estructurada con esquema fijo)."""

import base64
import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import anthropic
from pydantic import ValidationError

from po2so.models import PurchaseOrder

DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_PDF_BYTES = 30 * 1024 * 1024


class ExtractionError(Exception):
    def __init__(self, path: Path, reason: str):
        super().__init__(f"{Path(path).name}: {reason}")
        self.path = Path(path)
        self.reason = reason


_STR = {"type": "string"}
_OPT_STR = {"anyOf": [{"type": "string"}, {"type": "null"}]}
_AMOUNT = {"type": "string", "description": "Número tal cual el PO; se normaliza después"}


def _obj(props: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


SCHEMA = _obj(
    {
        "unreadable_reason": {
            "anyOf": [{"type": "string"}, {"type": "null"}],
            "description": "null si el PDF es un PO legible; si no, el motivo (escaneado ilegible, no es un PO...)",
        },
        "po_number": _STR,
        "customer_name": {"type": "string", "description": "Razón social del COMPRADOR que emite el PO (no 3nStar)"},
        "po_date": {"type": "string", "description": "YYYY-MM-DD"},
        "terms": _OPT_STR,
        "ship_to": {"type": "array", "items": _STR},
        "bill_to": {"type": "array", "items": _STR},
        "currency": _STR,
        "lines": {
            "type": "array",
            "items": _obj(
                {
                    "line_no": {"type": "integer"},
                    "customer_item": _OPT_STR,
                    "supplier_item": _STR,
                    "description": _STR,
                    "qty": _AMOUNT,
                    "unit_price": _AMOUNT,
                    "amount": _AMOUNT,
                    "required_date": {"anyOf": [{"type": "string"}, {"type": "null"}], "description": "YYYY-MM-DD"},
                }
            ),
        },
        "total": _AMOUNT,
        "notes": _OPT_STR,
    }
)

PROMPT = """Extrae este purchase order (PO) emitido por un cliente a 3nStar (el proveedor).

Reglas:
- customer_name: la empresa compradora que emite el PO, nunca 3nStar.
- supplier_item: el código de 3nStar/proveedor de cada línea (columna "Mfr. Part Number", "Supplier Part No", "P/N" o similar). customer_item: el código interno del cliente (Material Number, Item Number), o null si no hay.
- line_no: el número de ítem del PO; si no trae, numera 1, 2, 3...
- El PO puede tener varias páginas que repiten encabezado y totales: cada línea una sola vez y el total una sola vez.
- Ignora filas vacías o de relleno (por ejemplo "$ -").
- Montos y cantidades: cópialos como texto tal cual aparecen (pueden usar coma decimal); no hagas cálculos.
- Fechas en formato YYYY-MM-DD. Interpreta el formato del país del cliente (dd.mm.yyyy, dd-mm-yyyy, m/d/yyyy).
- ship_to y bill_to: una línea de dirección por elemento, tal cual el PO (ship_to suele ser un freight forwarder en Miami). Omite teléfonos y correos.
- notes: datos útiles que no encajan en otro campo (reseller, usuario final, instrucciones), o null.
- Si el documento no es un PO o no se puede leer, explica el motivo en unreadable_reason y deja lo demás vacío."""


def parse_amount(value: str | int | float | Decimal) -> Decimal:
    """Normaliza montos con coma o punto decimal y separadores de miles: '72,00', '1,086.00', '$ 7 2,00'."""
    if isinstance(value, (int, Decimal)):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    s = re.sub(r"[^\d,.\-]", "", str(value))
    if not s or s in "-.,":
        raise ValueError(f"monto vacío: {value!r}")
    if "," in s and "." in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        thou = "." if dec == "," else ","
        s = s.replace(thou, "").replace(dec, ".")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        if s.count(",") == 1 and len(tail) != 3:
            s = f"{head}.{tail}"
        else:
            s = s.replace(",", "")
    try:
        return Decimal(s)
    except InvalidOperation as e:
        raise ValueError(f"monto inválido: {value!r}") from e


def _normalize(data: dict[str, Any]) -> dict[str, Any]:
    data = dict(data)
    data.pop("unreadable_reason", None)
    data["total"] = parse_amount(data["total"])
    lines = []
    for ln in data.get("lines", []):
        ln = dict(ln)
        for k in ("qty", "unit_price", "amount"):
            ln[k] = parse_amount(ln[k])
        lines.append(ln)
    data["lines"] = lines
    return data


def extract_po(pdf_path: Path, client: Any, model: str = DEFAULT_MODEL) -> PurchaseOrder:
    pdf_path = Path(pdf_path)
    try:
        raw = pdf_path.read_bytes()
    except OSError as e:
        raise ExtractionError(pdf_path, f"no se pudo leer el archivo ({e.strerror})") from e
    if not raw.startswith(b"%PDF"):
        raise ExtractionError(pdf_path, "el archivo no es un PDF")
    if len(raw) > MAX_PDF_BYTES:
        raise ExtractionError(pdf_path, "el PDF supera 30 MB")

    try:
        response = _call(client, model, raw)
    except anthropic.APIError as e:
        raise ExtractionError(pdf_path, f"error de la API de Anthropic: {e}") from e
    return _parse_response(pdf_path, response)


def _call(client: Any, model: str, raw: bytes) -> Any:
    return client.messages.create(
        model=model,
        max_tokens=16000,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "document",
                        "source": {
                            "type": "base64",
                            "media_type": "application/pdf",
                            "data": base64.standard_b64encode(raw).decode("ascii"),
                        },
                    },
                    {"type": "text", "text": PROMPT},
                ],
            }
        ],
        output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
    )


def _parse_response(pdf_path: Path, response: Any) -> PurchaseOrder:
    if response.stop_reason == "refusal":
        raise ExtractionError(pdf_path, "el modelo rechazó procesar el documento")
    if response.stop_reason == "max_tokens":
        raise ExtractionError(pdf_path, "respuesta truncada (PO demasiado largo)")
    text = next((b.text for b in response.content if getattr(b, "type", None) == "text"), "")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ExtractionError(pdf_path, "la respuesta no es JSON válido") from e
    if not isinstance(data, dict):
        raise ExtractionError(pdf_path, "la respuesta no tiene el formato esperado")
    if data.get("unreadable_reason"):
        raise ExtractionError(pdf_path, f"PDF sin contenido legible: {data['unreadable_reason']}")
    try:
        return PurchaseOrder.model_validate(_normalize(data))
    except (KeyError, ValueError, TypeError, ValidationError) as e:
        raise ExtractionError(pdf_path, f"la respuesta no valida: {e}") from e
