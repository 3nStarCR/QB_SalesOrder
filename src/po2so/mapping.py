"""Equivalencias PO -> QuickBooks: cliente, perfil de sitio e item.

Nunca se adivina: si un cliente o un item no tiene equivalencia, queda en None y se
reporta un Issue de nivel error para que el PO vaya a revisión.
"""

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from po2so.models import Issue, POLine, PurchaseOrder

SiteProfile = Literal["FTZ_FIRST", "ONSITE_ONLY"]
SITE_PROFILES = ("FTZ_FIRST", "ONSITE_ONLY")
DEFAULT_PROFILE: SiteProfile = "FTZ_FIRST"


def norm_name(s: str) -> str:
    """Compara nombres ignorando mayúsculas, puntos, comas y espacios repetidos."""
    return re.sub(r"\s+", " ", re.sub(r"[.,]", "", s)).strip().upper()


def norm_item(s: str) -> str:
    return s.strip().upper()


@dataclass
class Maps:
    customers: dict[str, tuple[str, SiteProfile]] = field(default_factory=dict)  # norm po_name -> (qb, perfil)
    aliases: dict[tuple[str, str], str] = field(default_factory=dict)  # (qb_customer, po_item) -> qb_item
    qb_items: set[str] | None = None  # None = no hay lista de items de QB; no se verifica existencia


class MappedLine(BaseModel):
    source: POLine
    qb_item: str | None
    memo: str


class MappedOrder(BaseModel):
    po: PurchaseOrder
    qb_customer: str | None
    site_profile: SiteProfile | None
    lines: list[MappedLine]
    issues: list[Issue]


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return [{k.strip(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]


def load_maps(data_dir: Path) -> Maps:
    maps = Maps()
    for r in _rows(data_dir / "customers.csv"):
        profile = r.get("site_profile") or DEFAULT_PROFILE
        if profile not in SITE_PROFILES:
            raise ValueError(f"customers.csv: perfil inválido {profile!r} para {r['po_name']!r}")
        maps.customers[norm_name(r["po_name"])] = (r["qb_customer"], profile)
        # El nombre en QB también sirve como nombre de PO.
        maps.customers.setdefault(norm_name(r["qb_customer"]), (r["qb_customer"], profile))
    aliases = data_dir / "item_aliases.csv"
    if aliases.exists():
        for r in _rows(aliases):
            maps.aliases[(norm_name(r["qb_customer"]), norm_item(r["po_item"]))] = r["qb_item"]
    items = data_dir / "qb_items.csv"
    if items.exists():
        maps.qb_items = {norm_item(r["qb_item"]) for r in _rows(items) if r.get("qb_item")}
    return maps


def _memo(line: POLine, qb_item: str | None) -> str:
    parts = []
    if line.customer_item:
        parts.append(f"Cod. cliente: {line.customer_item}")
    if qb_item is None or norm_item(line.supplier_item) != norm_item(qb_item):
        parts.append(f"Cod. PO: {line.supplier_item.strip()}")
    parts.append(f"Linea PO: {line.line_no}")
    return " | ".join(parts)


def map_order(po: PurchaseOrder, maps: Maps) -> MappedOrder:
    issues: list[Issue] = []
    hit = maps.customers.get(norm_name(po.customer_name))
    qb_customer, profile = hit if hit else (None, None)
    if hit is None:
        issues.append(
            Issue(
                level="error",
                code="UNMAPPED_CUSTOMER",
                message=f"Cliente '{po.customer_name}' no está en customers.csv",
            )
        )

    lines: list[MappedLine] = []
    for ln in po.lines:
        code = norm_item(ln.supplier_item)
        qb_item: str | None
        if not code:
            qb_item = None
            issues.append(
                Issue(level="error", code="MISSING_ITEM", message="Línea sin código de 3nStar", line_no=ln.line_no)
            )
        else:
            alias = maps.aliases.get((norm_name(qb_customer), code)) if qb_customer else None
            qb_item = alias or ln.supplier_item.strip()
            if maps.qb_items is not None and norm_item(qb_item) not in maps.qb_items:
                issues.append(
                    Issue(
                        level="error",
                        code="UNKNOWN_ITEM",
                        message=f"Item '{qb_item}' no existe en QB ni tiene equivalencia (item_aliases.csv)",
                        line_no=ln.line_no,
                    )
                )
                qb_item = None
        lines.append(MappedLine(source=ln, qb_item=qb_item, memo=_memo(ln, qb_item)))

    return MappedOrder(po=po, qb_customer=qb_customer, site_profile=profile, lines=lines, issues=issues)
