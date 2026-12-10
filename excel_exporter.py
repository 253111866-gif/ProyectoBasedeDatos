import os
import openpyxl
from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
from openpyxl.utils import get_column_letter

MORADO = "5B21B6"
LAVANDA = "EDE9FE"
ALERTA = "E9D5FF"
BORDE = Border(left=Side(style="thin", color="DDD6FE"), right=Side(style="thin", color="DDD6FE"),
               top=Side(style="thin", color="DDD6FE"), bottom=Side(style="thin", color="DDD6FE"))


def dias_de_periodo(texto):
    if "Día" in texto:
        return 0
    if "Quincenal" in texto:
        return 15
    if "Mensual" in texto:
        return 30
    return None


def encabezado(ws, columnas, fila=1):
    for c, titulo in enumerate(columnas, 1):
        celda = ws.cell(row=fila, column=c, value=titulo)
        celda.fill = PatternFill(start_color=MORADO, end_color=MORADO, fill_type="solid")
        celda.font = Font(bold=True, color="FFFFFF")
        celda.alignment = Alignment(horizontal="center")
        celda.border = BORDE


def escribir(ws, filas, fila_inicio=2, moneda=()):
    for r, fila in enumerate(filas, fila_inicio):
        for c, valor in enumerate(fila, 1):
            celda = ws.cell(row=r, column=c, value=valor)
            celda.border = BORDE
            if c in moneda:
                celda.number_format = '"$"#,##0.00'


def generar_reporte_excel(db, periodo, ruta_salida):
    dias = dias_de_periodo(periodo)
    productos = db.get_productos()
    mayoreo = db.get_mayoreo()
    pedidos = db.get_pedidos(dias=dias)
    movimientos = db.get_movimientos(dias=dias)
    por_tipo = {t["tipo_venta"]: t for t in db.get_ventas_por_tipo(dias)}

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Resumen y Corte"
    ws["A1"] = f"PRODUCTOS DE BELLEZA MENDOZA - REPORTE {periodo.upper()}"
    ws["A1"].font = Font(size=14, bold=True, color=MORADO)

    validos = [p for p in pedidos if p["estado"] != "Cancelado"]
    def suma(forma):
        return sum(p["total"] for p in validos if p["forma_pago"] == forma)
    menudeo = por_tipo.get("Menudeo", {})
    may = por_tipo.get("Mayoreo", {})
    indicadores = [
        ("Tickets válidos", len(validos)),
        ("Ingresos totales", sum(p["total"] for p in validos)),
        ("Efectivo", suma("Efectivo")),
        ("Tarjeta", suma("Tarjeta")),
        ("Transferencia", suma("Transferencia")),
        ("Piezas vendidas en menudeo", menudeo.get("piezas") or 0),
        ("Importe de menudeo", menudeo.get("importe") or 0),
        ("Piezas vendidas en mayoreo", may.get("piezas") or 0),
        ("Importe de mayoreo", may.get("importe") or 0),
        ("Valor del inventario (costo)", sum(p["precio_compra"] * p["existencias"] for p in productos)),
        ("Valor del inventario (público)", sum(p["precio"] * p["existencias"] for p in productos)),
    ]
    encabezado(ws, ["Indicador", "Valor"], fila=3)
    escribir(ws, indicadores, fila_inicio=4)
    for r, (nombre, valor) in enumerate(indicadores, 4):
        if "Importe" in nombre or nombre in ("Ingresos totales", "Efectivo", "Tarjeta", "Transferencia") or "Valor" in nombre:
            ws.cell(row=r, column=2).number_format = '"$"#,##0.00'

    wi = wb.create_sheet("Inventario Actual")
    encabezado(wi, ["SKU", "Producto", "Marca", "Tono / Presentación", "Categoría", "P. compra", "P. público", "Existencias", "Mínimo", "Estado", "Caducidad"])
    filas = [[p["codigo_sku"], p["nombre"], p["marca"], p["tono_presentacion"], p["categoria_nombre"], p["precio_compra"],
              p["precio"], p["existencias"], p["stock_minimo"],
              "REABASTECER" if p["existencias"] <= p["stock_minimo"] else "ÓPTIMO", p["fecha_caducidad"] or "N/A"] for p in productos]
    escribir(wi, filas, moneda=(6, 7))
    for r, p in enumerate(productos, 2):
        wi.cell(row=r, column=10).fill = PatternFill(start_color=ALERTA if p["existencias"] <= p["stock_minimo"] else LAVANDA,
                                                     end_color=ALERTA if p["existencias"] <= p["stock_minimo"] else LAVANDA, fill_type="solid")

    wm = wb.create_sheet("Productos Mayoreo")
    encabezado(wm, ["SKU", "Producto", "Tono / Presentación", "Desde (piezas)", "P. público", "P. mayoreo", "Ahorro por pieza", "Existencias"])
    escribir(wm, [[m["codigo_sku"], m["nombre"], m["tono_presentacion"], m["cantidad_minima"], m["precio"], m["precio_mayoreo"],
                   m["precio"] - m["precio_mayoreo"], m["existencias"]] for m in mayoreo], moneda=(5, 6, 7))

    wv = wb.create_sheet("Tickets y Ventas")
    encabezado(wv, ["Folio", "Fecha", "Cliente", "Vendedor", "Estado", "Pago", "Envío", "Total"])
    escribir(wv, [[p["folio"], p["fecha"], p["cliente_nombre"], p["vendedor_nombre"], p["estado"], p["forma_pago"],
                   p["costo_envio"], p["total"]] for p in pedidos], moneda=(7, 8))

    wk = wb.create_sheet("Movimientos Kardex")
    encabezado(wk, ["ID", "Fecha", "SKU", "Producto", "Tipo", "Cantidad", "Motivo", "Responsable"])
    escribir(wk, [[m["id_movimiento"], m["fecha"], m["codigo_sku"], m["producto_nombre"], m["tipo"], m["cantidad"],
                   m["motivo"], m["usuario_nombre"]] for m in movimientos])

    for hoja in wb.worksheets:
        for col in hoja.columns:
            letra = get_column_letter(col[0].column)
            ancho = max(len(str(c.value)) if c.value is not None else 0 for c in col)
            hoja.column_dimensions[letra].width = min(max(ancho + 3, 14), 38)

    carpeta = os.path.dirname(ruta_salida)
    if carpeta:
        os.makedirs(carpeta, exist_ok=True)
    wb.save(ruta_salida)
