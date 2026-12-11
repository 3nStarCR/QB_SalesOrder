# QB_SalesOrder · po2so

Convierte PO de clientes en PDF (cada cliente con su formato) en un Excel listo para importar como
**Sales Orders** en QuickBooks Desktop Enterprise con **SaasAnt Transactions**.

Flujo: `PDF → Claude extrae el PO → equivalencias (cliente/item) → validaciones → Excel`.

## Instalación

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Credenciales de Anthropic: `ant auth login` (o definir la variable `ANTHROPIC_API_KEY`).

Guía paso a paso para Windows: [docs/COMO_PROBAR.md](docs/COMO_PROBAR.md).

## Uso

```bash
po2so convert PO1.pdf PO2.pdf PO3.pdf --out sales_orders.xlsx --data data --log data/processed.csv
```

El Excel trae dos hojas:

- **Importar SaasAnt**: una fila por línea de PO, solo de los PO sin errores. `Order No` = número del PO
  (si pasa de 11 caracteres, límite de QB, queda vacío y QB lo numera; el PO siempre va en `PO No`).
  `Inventory Site` va vacía en este MVP (Fase 3).
  `Terms` va vacía: QB usa los términos ya configurados en cada cliente.
- **Revisión**: una fila por PO (o por PDF que no se pudo leer) con estado `OK` / `REVISAR` y las alertas.

Código de salida: 0 si al menos un PO quedó listo, 1 si ninguno. Los PO importables se anotan en
`--log`; si el mismo cliente + PO vuelve a llegar, sale como `DUPLICATE_PO`.
Para regenerar un Excel (por ejemplo, si falló la importación en SaasAnt) usa `--reprocess`.

## Tablas de equivalencias (`data/`)

| Archivo | Columnas | Uso |
|---|---|---|
| `customers.csv` | `po_name,qb_customer,site_profile` | Nombre del cliente en el PO → nombre exacto en QB. Perfil `FTZ_FIRST` (defecto) u `ONSITE_ONLY` (clientes de US). |
| `item_aliases.csv` | `qb_customer,po_item,qb_item` | Códigos del cliente que no son el SKU de 3nStar (ej. Nexsys `POS-EW3` → `EW3P`). |
| `qb_items.csv` (opcional) | `qb_item` | Lista de items de QB. Si existe, un item que no esté ahí sale como `UNKNOWN_ITEM` y el PO va a revisión. |

La comparación de nombres ignora mayúsculas, puntos, comas y espacios dobles. Nunca se adivina un
cliente ni un SKU: si falta la equivalencia, el PO va a **Revisión**.

## Validaciones

`UNMAPPED_CUSTOMER`, `MISSING_ITEM`, `UNKNOWN_ITEM`, `LINE_AMOUNT` (cant. × precio ≠ monto, tolerancia 0.01),
`TOTAL_MISMATCH` (suma de líneas ≠ total del PO), `NO_LINES`, `CURRENCY` (distinta de USD), `DUPLICATE_PO`.

## Tests

```bash
pytest                      # unitarios (sin API)
pytest -m live              # extracción real de los 3 PO de prueba; requiere credenciales
```

## Pendiente

- Validar las columnas contra una plantilla real de SaasAnt (son provisionales).
- Fase 3: inventario por sitio (FTZ / Onsite) y back orders. Fase 5: creación directa vía Web Connector.
