import os

ANCHO = 44


def generar_ticket_archivo(info, cliente, vendedor, forma_pago, items, costo_envio, total, carpeta, recibido=None, cambio=None):
    os.makedirs(carpeta, exist_ok=True)
    linea = "-" * ANCHO
    doble = "=" * ANCHO
    lineas = [
        doble,
        "PRODUCTOS DE BELLEZA MENDOZA".center(ANCHO),
        doble,
        f"FOLIO:    {info['folio']}",
        f"FECHA:    {info['fecha']}",
        f"ATENDIÓ:  {vendedor}",
        f"CLIENTE:  {cliente}",
        f"PAGO:     {forma_pago}",
        linea,
        "CANT  DESCRIPCIÓN                  IMPORTE",
        linea,
    ]
    subtotal = 0.0
    for it in items:
        importe = it["cantidad"] * it["precio_unitario"]
        subtotal += importe
        nombre = f"{it['nombre']} ({it['tono_presentacion']})"[:26]
        lineas.append(f"{it['cantidad']:<5} {nombre:<26} ${importe:>8.2f}")
        lineas.append(f"      ${it['precio_unitario']:.2f} c/u - {it['tipo_precio']}")
    lineas += [
        linea,
        f"SUBTOTAL:{'$' + format(subtotal, '.2f'):>{ANCHO - 9}}",
        f"ENVÍO:{'$' + format(costo_envio, '.2f'):>{ANCHO - 6}}",
        f"TOTAL PAGADO:{'$' + format(total, '.2f'):>{ANCHO - 13}}",
    ]
    if recibido is not None:
        lineas += [
            f"RECIBIDO:{'$' + format(recibido, '.2f'):>{ANCHO - 9}}",
            f"CAMBIO:{'$' + format(cambio, '.2f'):>{ANCHO - 7}}",
        ]
    lineas += [
        doble,
        "Gracias por tu compra".center(ANCHO),
    ]
    texto = "\n".join(lineas)
    ruta = os.path.join(carpeta, f"{info['folio']}.txt")
    with open(ruta, "w", encoding="utf-8") as archivo:
        archivo.write(texto)
    return ruta, texto
