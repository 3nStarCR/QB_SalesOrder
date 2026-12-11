"""Modelos del PO tal como viene del cliente (antes de mapear a QuickBooks)."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class POLine(BaseModel):
    line_no: int = Field(description="Número de línea/ítem del PO (ej. 10, 20... en Ingram; 1, 2... si no trae)")
    customer_item: str | None = Field(
        default=None, description="Código interno del cliente (Material Number, Item Number). Va al Memo."
    )
    supplier_item: str = Field(
        description="Código de 3nStar/proveedor: Mfr. Part Number, Supplier Part No o P/N. Es el Item de QB."
    )
    description: str
    qty: Decimal
    unit_price: Decimal
    amount: Decimal
    required_date: date | None = Field(default=None, description="Fecha requerida de la línea, si existe")


class PurchaseOrder(BaseModel):
    po_number: str
    customer_name: str = Field(description="Razón social del cliente que emite el PO (comprador)")
    po_date: date
    terms: str | None = None
    ship_to: list[str] = Field(description="Dirección de despacho, una línea por elemento, tal cual el PO")
    bill_to: list[str] = Field(default_factory=list)
    currency: str = "USD"
    lines: list[POLine]
    total: Decimal = Field(description="Total del PO (una sola vez, aunque se repita en cada página)")
    notes: str | None = None


class Issue(BaseModel):
    level: Literal["error", "warning"]
    code: str
    message: str
    line_no: int | None = None
