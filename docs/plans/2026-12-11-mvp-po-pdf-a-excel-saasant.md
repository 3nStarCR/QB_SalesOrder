# MVP PO PDF → Excel SaasAnt: plan de implementación

> **Para agentes:** SUB-SKILL REQUERIDO: usar superpowers:subagent-driven-development (recomendado) o superpowers:executing-plans para implementar este plan tarea por tarea. Los pasos usan checkboxes (`- [ ]`).

**Goal:** Convertir PO de clientes en PDF (formatos distintos) en un Excel listo para importar como Sales Orders con SaasAnt Transactions en QB Desktop Enterprise, con mapeo de cliente/item y chequeos de totales.

**Architecture:** CLI en Python. Claude lee el PDF y devuelve el PO en un esquema fijo (tool use con salida estructurada); luego, código determinista aplica las tablas de equivalencias (CSV), valida y escribe el Excel. Sin conexión a QB en este plan: el inventario por sitio (Fase 3) y la integración directa (Fase 5) van en planes aparte.

**Tech Stack:** Python 3.12, `anthropic` SDK (modelo `claude-sonnet-5-5`), `pydantic` v2, `openpyxl`, `typer`, `pytest`.

**Spec:** [Plan de desarrollo (Claude Doc)](https://claude.ai/artifact/5WAAfrAV55pd9s8bX6vr4s), Fases 1 y 2. Prueba previa: `/mnt/project-files/pruebas/Prueba_3_PO_SalesOrders.xlsx`.

## Global Constraints

- El Item de QB es el código de 3nStar que trae el PO ("Mfr. Part Number" en Ingram, "Supplier Part No" en Amoury, "P/N" en Nexsys); el código interno del cliente va al Memo.
- Customer de QB = nombre tal cual en `customers.csv` (confirmados: `INGRAM MICRO S.A.C.`, `The Amoury Company, Ltd.`, `Nexsys de Chile SPA`).
- Si un cliente o SKU no tiene equivalencia, la línea se marca `REVISAR`: nunca se adivina.
- Equivalencia confirmada: Nexsys `POS-EW3` → `EW3P`. Las garantías EW* son Inventory Part (sin excepción).
- Ship To = dirección que trae el PO (normalmente el freight forwarder en Miami), tal cual.
- Ship Date = fecha requerida del PO, solo referencial; vacía si el PO no la trae.
- Moneda USD; fechas en Excel `mm/dd/yyyy`.
- Columna `Inventory Site` vacía en este MVP (se llena en la Fase 3).
- Columnas del Excel provisionales: validar con un archivo real de SaasAnt antes de producción.

## Review Focus

1. Coma decimal y separador de miles mezclados (`72,00`, `1,086.00`): los montos deben salir 72.00 y 1086.00 → test en Task 5 (`test_amounts_normalized`).
2. PO de varias páginas que repiten encabezado y totales (Ingram, 3 páginas): 33 líneas, sin duplicar ni triplicar totales → test en Task 5 (`test_ingram_multipage`).
3. Filas de relleno vacías (`$ -` en Nexsys) no deben crear líneas → test en Task 5 (`test_nexsys_skips_blank_rows`).
4. PDF escaneado o sin texto: error claro por archivo, el resto del lote sigue → test en Task 6 (`test_batch_continues_on_bad_pdf`).
5. Mismo PO procesado dos veces: se avisa como duplicado → test en Task 3 (`test_duplicate_po_flagged`).

---

### Task 1: Proyecto y modelos

**Files:**
- Create: `pyproject.toml`, `src/po2so/__init__.py`, `src/po2so/models.py`
- Test: `tests/test_models.py`

**Interfaces:**
- Produces:
  - `POLine(line_no: int, customer_item: str | None, supplier_item: str, description: str, qty: Decimal, unit_price: Decimal, amount: Decimal, required_date: date | None)`
  - `PurchaseOrder(po_number: str, customer_name: str, po_date: date, terms: str | None, ship_to: list[str], bill_to: list[str], currency: str, lines: list[POLine], total: Decimal, notes: str | None)`
  - `Issue(level: Literal["error","warning"], code: str, message: str, line_no: int | None = None)`

- [ ] **Step 1: Test** `test_purchase_order_roundtrip`: construir el PO de Amoury (023577, 1 línea POSCD350, qty 20, 34.00, total 680.00) y verificar que `PurchaseOrder.model_validate(po.model_dump())` == po y que `qty` y montos son `Decimal`.
- [ ] **Step 2:** `pytest tests/test_models.py -v` → FAIL (módulo no existe).
- [ ] **Step 3:** Implementar los modelos pydantic en `src/po2so/models.py`.
- [ ] **Step 4:** `pytest tests/test_models.py -v` → PASS.
- [ ] **Step 5:** Commit `feat: modelos de PO`.

### Task 2: Tablas de equivalencias y mapeo

**Files:**
- Create: `src/po2so/mapping.py`, `data/customers.csv`, `data/item_aliases.csv`
- Test: `tests/test_mapping.py`

**Interfaces:**
- Consumes: `PurchaseOrder`, `POLine`, `Issue`
- Produces:
  - `load_maps(data_dir: Path) -> Maps`
  - `map_order(po: PurchaseOrder, maps: Maps) -> MappedOrder`
  - `MappedOrder(po: PurchaseOrder, qb_customer: str | None, site_profile: Literal["FTZ_FIRST","ONSITE_ONLY"] | None, lines: list[MappedLine], issues: list[Issue])`
  - `MappedLine(source: POLine, qb_item: str | None, memo: str)`
- `customers.csv`: `po_name,qb_customer,site_profile` (perfil por defecto `FTZ_FIRST`; clientes de US `ONSITE_ONLY`).
- `item_aliases.csv`: `qb_customer,po_item,qb_item` (fila inicial: `Nexsys de Chile SPA,POS-EW3,EW3P`). Sin alias → `qb_item = supplier_item`.

- [ ] **Step 1: Tests**
  - `test_alias_applied`: Nexsys `POS-EW3` → `qb_item == "EW3P"` y memo contiene `POS-EW3`.
  - `test_supplier_item_passthrough`: Ingram `SC050` → `SC050`; memo contiene el Material Number `5256729`.
  - `test_unknown_customer_flagged`: cliente que no está en `customers.csv` → `qb_customer is None` y un `Issue(level="error", code="UNMAPPED_CUSTOMER")`.
- [ ] **Step 2:** Correr → FAIL.
- [ ] **Step 3:** Implementar `load_maps` y `map_order`. La comparación de nombres ignora mayúsculas, puntos y espacios dobles.
- [ ] **Step 4:** Correr → PASS.
- [ ] **Step 5:** Commit `feat: mapeo de clientes e items`.

### Task 3: Validaciones

**Files:**
- Create: `src/po2so/validate.py`
- Test: `tests/test_validate.py`

**Interfaces:**
- Consumes: `MappedOrder`, `Issue`
- Produces: `validate(order: MappedOrder, processed_log: Path) -> list[Issue]`; `record_processed(order: MappedOrder, processed_log: Path) -> None` (CSV `qb_customer,po_number,processed_at`).

- [ ] **Step 1: Tests**
  - `test_total_mismatch`: suma de líneas 600 vs total 680 → `code="TOTAL_MISMATCH"`, error.
  - `test_line_amount_mismatch`: qty 20 × 34.00 ≠ 700.00 → `code="LINE_AMOUNT"` con `line_no`, tolerancia 0.01.
  - `test_duplicate_po_flagged`: mismo cliente + PO ya en el log → `code="DUPLICATE_PO"`, error.
  - `test_valid_po_ok`: PO de Amoury bien formado y no procesado antes → lista vacía.
- [ ] **Step 2:** Correr → FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** Correr → PASS.
- [ ] **Step 5:** Commit `feat: validaciones de PO`.

### Task 4: Excel para SaasAnt

**Files:**
- Create: `src/po2so/excel.py`
- Test: `tests/test_excel.py`

**Interfaces:**
- Consumes: `MappedOrder`, `Issue`
- Produces: `write_workbook(orders: list[tuple[MappedOrder, list[Issue]]], path: Path) -> None`
- Hoja `Importar SaasAnt`, encabezados exactos en este orden: `Order No, Customer, Order Date, PO No, Ship Date (ref.), Terms, Ship To Line1, Ship To Line2, Ship To Line3, Ship To City/Country, Product/Service, Description, Qty, Rate, Amount, Inventory Site, Memo`. `Order No` = `SO-<po_number>`.
- Hoja `Revisión`: una fila por PO: `PO, Cliente, Líneas, Total PO, Suma líneas, Estado (OK/REVISAR), Alertas`.
- Un PO con errores se escribe solo en `Revisión`, no en la hoja de importación.

- [ ] **Step 1: Tests**
  - `test_headers_exact`: la fila 1 coincide con la lista de arriba.
  - `test_one_row_per_line`: Ingram (33 líneas) + Amoury (1) → 34 filas de datos.
  - `test_errors_excluded_from_import`: PO con `TOTAL_MISMATCH` → 0 filas en importación, `REVISAR` en Revisión.
  - `test_inventory_site_blank`: la columna `Inventory Site` está vacía.
- [ ] **Step 2:** Correr → FAIL.
- [ ] **Step 3:** Implementar con openpyxl (formato `mm/dd/yyyy` y `#,##0.00`).
- [ ] **Step 4:** Correr → PASS.
- [ ] **Step 5:** Commit `feat: escritura de Excel SaasAnt`.

### Task 5: Extracción con Claude

**Files:**
- Create: `src/po2so/extract.py`, `tests/fixtures/{ingram_4508431160,amoury_023577,nexsys_PC-00084510}.pdf`, `tests/fixtures/*.expected.json`
- Test: `tests/test_extract.py`

**Interfaces:**
- Consumes: `PurchaseOrder`
- Produces: `extract_po(pdf_path: Path, client: anthropic.Anthropic, model: str = "claude-sonnet-5-5") -> PurchaseOrder`; lanza `ExtractionError(path, reason)` si el PDF no tiene contenido legible o la respuesta no valida.
- Envía el PDF como bloque `document` (base64) y fuerza una herramienta `record_purchase_order` cuyo `input_schema` es `PurchaseOrder.model_json_schema()`. El prompt indica: usar el código del proveedor (3nStar) como `supplier_item`, ignorar encabezados y totales repetidos por página, ignorar filas vacías y convertir montos con coma decimal.

- [ ] **Step 1: Tests**
  - Unitarios con cliente falso que devuelve el JSON esperado: `test_parses_tool_output`, `test_invalid_output_raises`.
  - En vivo (`@pytest.mark.live`, requiere `ANTHROPIC_API_KEY`), comparando con `*.expected.json`:
    - `test_ingram_multipage`: 33 líneas, qty total 1397, total 143434.00, línea 150 = `P715-50W-8240W11` a 1086.00.
    - `test_amoury`: 1 línea `POSCD350`, qty 20, 34.00, total 680.00, `customer_item == "AD-POSCD350"`.
    - `test_nexsys_skips_blank_rows`: 1 línea `POS-EW3`, qty 2, total 144.00.
    - `test_amounts_normalized`: Nexsys `unit_price == Decimal("72.00")`.
- [ ] **Step 2:** `pytest tests/test_extract.py -v` (unitarios) → FAIL.
- [ ] **Step 3:** Implementar `extract_po`.
- [ ] **Step 4:** `pytest tests/test_extract.py -v -m "live or not live"` → PASS los 6.
- [ ] **Step 5:** Commit `feat: extracción de PO con Claude`.

### Task 6: CLI por lote

**Files:**
- Create: `src/po2so/cli.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: `extract_po`, `load_maps`, `map_order`, `validate`, `record_processed`, `write_workbook`
- Produces: comando `po2so convert <pdf>... --out <xlsx> --data <dir> --log <csv>`; código de salida 0 si al menos un PO pasó, 1 si ninguno.

- [ ] **Step 1: Tests** (con `extract_po` simulado)
  - `test_batch_end_to_end`: 3 PDF → Excel con 35 filas de importación y 3 OK en Revisión; los 3 quedan en el log.
  - `test_batch_continues_on_bad_pdf`: un `ExtractionError` en uno → los otros 2 se escriben; Revisión muestra el archivo fallido con el motivo.
- [ ] **Step 2:** Correr → FAIL.
- [ ] **Step 3:** Implementar con typer. Solo se registra en el log lo que entra a la hoja de importación.
- [ ] **Step 4:** `pytest -v` → todo PASS.
- [ ] **Step 5:** Commit `feat: CLI de conversión por lote`.

---

## Planes siguientes (fuera de este plan)

- **Fase 3, inventario y reglas de origen:** leer existencia y comprometido por sitio (`ItemSitesQuery` / QODBC) y aplicar las reglas confirmadas: FTZ primero salvo perfil `ONSITE_ONLY`, una línea nunca se reparte entre sitios, alerta si no alcanza con propuesta de disponible + BO, aviso de nacionalización.
- **Fase 4, pantalla de revisión** donde el vendedor decide BO o parcial.
- **Fase 5, creación directa del Sales Order** vía Web Connector.
