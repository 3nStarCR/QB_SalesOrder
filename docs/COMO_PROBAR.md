# Cómo probar po2so en Windows

Tiempo: unos 15 minutos la primera vez.

## 1. Instalar Python (una sola vez)

1. Entra a https://www.python.org/downloads/ y descarga la versión más reciente para Windows.
2. Al instalar, **marca la casilla "Add python.exe to PATH"** y dale *Install Now*.

## 2. Descargar el programa (una sola vez)

1. En https://github.com/3nStarCR/QB_SalesOrder pulsa el botón verde **Code → Download ZIP**.
2. Descomprime el ZIP en `C:\po2so`. Queda una carpeta `C:\po2so\QB_SalesOrder-main`.

## 3. Instalar (una sola vez)

Abre **PowerShell** (menú Inicio → escribe "PowerShell") y pega:

```powershell
cd C:\po2so\QB_SalesOrder-main
py -m pip install -e .
```

## 4. Crear la clave de Claude (una sola vez)

1. Entra a https://console.anthropic.com e inicia sesión (es una cuenta distinta a claude.ai).
2. En **Billing** carga crédito (con 5 USD alcanza para cientos de PO).
3. En **API Keys → Create Key**, copia la clave (empieza con `sk-ant-`). Guárdala; no se vuelve a mostrar.

## 5. Probar con los 3 PO de ejemplo

En PowerShell, dentro de `C:\po2so\QB_SalesOrder-main`:

```powershell
$env:ANTHROPIC_API_KEY = "sk-ant-PEGA-TU-CLAVE-AQUI"
py -m po2so.cli convert tests\fixtures\ingram_4508431160.pdf tests\fixtures\amoury_023577.pdf tests\fixtures\nexsys_PC-00084510.pdf --out prueba.xlsx --reprocess
```

Abre `prueba.xlsx`: la hoja **Importar SaasAnt** debe tener 35 filas y **Revisión** 3 PO en `OK`.

## 6. Usarlo con tus PO

```powershell
py -m po2so.cli convert "C:\ruta\al\PO.pdf" --out sales_orders.xlsx
```

Puedes poner varios PDF separados por espacio. La clave (`$env:ANTHROPIC_API_KEY = ...`) hay que
ponerla cada vez que abres una ventana nueva de PowerShell.

`--reprocess` sirve para repetir un PO que ya procesaste (si no, sale como duplicado).
