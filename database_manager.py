import os
import re
import sys
from datetime import datetime
from PyQt6 import uic, QtWidgets, QtCore, QtGui
from PyQt6.QtWidgets import QMessageBox, QTableWidgetItem, QFileDialog, QInputDialog

from database_manager import DatabaseManager
from excel_exporter import generar_reporte_excel
from ticket_generator import generar_ticket_archivo

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.join(BASE_DIR, "ui")
TICKETS_DIR = os.path.join(BASE_DIR, "tickets")
EXPORTS_DIR = os.path.join(BASE_DIR, "exports")
COLOR_BAJO = QtGui.QColor("#E9D5FF")
ROL_DUENO = "DUEÑO"
PATRON_CANTIDAD = re.compile(r"^\s*(\d+)\s*\*\s*(.*)$")


def dinero(valor):
    return f"${float(valor):,.2f}"


def preparar_tabla(tabla, alto_fila=None):
    tabla.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
    tabla.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
    tabla.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
    tabla.setAlternatingRowColors(True)
    tabla.verticalHeader().setVisible(False)
    tabla.horizontalHeader().setStretchLastSection(True)
    if alto_fila:
        tabla.verticalHeader().setDefaultSectionSize(alto_fila)


def llenar_tabla(tabla, encabezados, filas, datos=None, resaltar=None):
    tabla.setColumnCount(len(encabezados))
    tabla.setHorizontalHeaderLabels(encabezados)
    tabla.setRowCount(len(filas))
    for r, fila in enumerate(filas):
        for c, valor in enumerate(fila):
            item = QTableWidgetItem(str(valor))
            if datos is not None:
                item.setData(QtCore.Qt.ItemDataRole.UserRole, datos[r])
            if resaltar and resaltar[r]:
                item.setBackground(COLOR_BAJO)
                fuente = item.font()
                fuente.setBold(True)
                item.setFont(fuente)
            tabla.setItem(r, c, item)
    tabla.resizeColumnsToContents()


def dato_de_fila(tabla, fila):
    return tabla.item(fila, 0).data(QtCore.Qt.ItemDataRole.UserRole)


def precio_aplicado(producto, cantidad):
    if producto.get("precio_mayoreo") is not None and cantidad >= producto["cantidad_minima"]:
        return producto["precio_mayoreo"], "Mayoreo"
    return producto["precio"], "Menudeo"


def texto_mayoreo(producto):
    if producto.get("precio_mayoreo") is None:
        return "No aplica"
    return f"{dinero(producto['precio_mayoreo'])} desde {producto['cantidad_minima']} pzas"


class LoginController(QtWidgets.QWidget):
    def __init__(self, db):
        super().__init__()
        uic.loadUi(os.path.join(UI_DIR, "login.ui"), self)
        self.db = db
        self.ventana_activa = None
        self.cmbRol.currentTextChanged.connect(self.cargar_usuarios)
        self.cmbUsuario.currentIndexChanged.connect(self.mostrar_horario)
        self.btnLogin.clicked.connect(self.iniciar_sesion)
        self.txtContrasena.returnPressed.connect(self.iniciar_sesion)
        self.cargar_usuarios(self.cmbRol.currentText())

    def rol_interno(self):
        return "DUENO" if self.cmbRol.currentText() == ROL_DUENO else "VENDEDOR"

    def cargar_usuarios(self, _texto=None):
        self.cmbUsuario.clear()
        for u in self.db.get_usuarios_por_rol(self.rol_interno()):
            self.cmbUsuario.addItem(f"{u['usuario']} ({u['nombre_completo']})", u)
        self.mostrar_horario()

    def mostrar_horario(self, _indice=None):
        datos = self.cmbUsuario.currentData()
        if datos:
            self.lblHorarioInfo.setText(f"Horario asignado: {datos['horario_labor']}")
        else:
            self.lblHorarioInfo.setText("Horario asignado: -")

    def iniciar_sesion(self):
        usuario = self.cmbUsuario.currentText().split(" (")[0].strip()
        user = self.db.autenticar(self.rol_interno(), usuario, self.txtContrasena.text())
        if not user:
            QMessageBox.warning(self, "Acceso denegado", "Usuario o contraseña incorrectos para este panel.")
            return
        self.txtContrasena.clear()
        if user["rol"] == "VENDEDOR":
            self.ventana_activa = VendedorController(self.db, user, self)
        else:
            self.ventana_activa = DuenoController(self.db, user, self)
        self.ventana_activa.show()
        self.hide()


class CobroDialog(QtWidgets.QDialog):
    def __init__(self, total, parent=None):
        super().__init__(parent)
        uic.loadUi(os.path.join(UI_DIR, "cobro.ui"), self)
        self.total = round(total, 2)
        self.forma_pago = "Efectivo"
        self.recibido = None
        self.cambio = None
        self.lblTotalCobro.setText(dinero(self.total))
        self.cmbMetodo.currentTextChanged.connect(self.actualizar)
        self.spnRecibido.valueChanged.connect(self.actualizar)
        for boton, monto in ((self.btn50, 50), (self.btn100, 100), (self.btn200, 200), (self.btn500, 500)):
            boton.clicked.connect(lambda _=False, m=monto: self.spnRecibido.setValue(m))
        self.btnExacto.clicked.connect(lambda: self.spnRecibido.setValue(self.total))
        self.btnConfirmar.clicked.connect(self.confirmar)
        self.btnCancelarCobro.clicked.connect(self.reject)
        self.actualizar()
        self.spnRecibido.setFocus()
        self.spnRecibido.selectAll()

    def actualizar(self, _valor=None):
        es_efectivo = self.cmbMetodo.currentText() == "Efectivo"
        self.frameEfectivo.setVisible(es_efectivo)
        diferencia = round(self.spnRecibido.value() - self.total, 2)
        if diferencia >= 0:
            self.lblCambio.setText(f"Cambio: {dinero(diferencia)}")
        else:
            self.lblCambio.setText(f"Faltan: {dinero(-diferencia)}")
        self.btnConfirmar.setEnabled(not es_efectivo or diferencia >= 0)

    def confirmar(self):
        self.forma_pago = self.cmbMetodo.currentText()
        if self.forma_pago == "Efectivo":
            self.recibido = self.spnRecibido.value()
            self.cambio = round(self.recibido - self.total, 2)
        self.accept()


class CajaWidget(QtWidgets.QWidget):
    def __init__(self, db, user, al_vender=None):
        super().__init__()
        uic.loadUi(os.path.join(UI_DIR, "caja.ui"), self)
        self.db = db
        self.user = user
        self.al_vender = al_vender
        self.carrito = []
        self.productos = []
        self.categoria = 0
        preparar_tabla(self.tblCatalogoPOS, 36)
        preparar_tabla(self.tblCarrito, 36)
        self.rootLayout.setStretch(0, 3)
        self.rootLayout.setStretch(1, 2)
        self.crear_categorias()
        self.cargar_clientes()
        self.txtBuscarProd.textChanged.connect(self.cargar_catalogo)
        self.txtBuscarProd.returnPressed.connect(self.buscar_y_agregar)
        self.tblCatalogoPOS.cellClicked.connect(self.clic_producto)
        self.btnMas.clicked.connect(lambda: self.cambiar_cantidad(1))
        self.btnMenos.clicked.connect(lambda: self.cambiar_cantidad(-1))
        self.btnQuitarCarrito.clicked.connect(self.quitar_linea)
        self.chkEnvioForaneo.stateChanged.connect(lambda _valor: self.refrescar_carrito())
        self.btnNuevoClienteRapido.clicked.connect(self.nuevo_cliente)
        self.btnCancelarVenta.clicked.connect(self.cancelar_venta)
        self.btnCorte.clicked.connect(self.corte)
        self.btnCobrar.clicked.connect(self.cobrar)
        QtGui.QShortcut(QtGui.QKeySequence("F2"), self, activated=self.txtBuscarProd.setFocus)
        QtGui.QShortcut(QtGui.QKeySequence("F4"), self, activated=self.cobrar)
        QtGui.QShortcut(QtGui.QKeySequence("Del"), self.tblCarrito, activated=self.quitar_linea)
        self.cargar_catalogo()
        self.refrescar_carrito()
        self.txtBuscarProd.setFocus()

    def crear_categorias(self):
        self.grupo_categorias = QtWidgets.QButtonGroup(self)
        self.grupo_categorias.setExclusive(True)
        opciones = [("Todos", 0)] + [(c["nombre"], c["id_categoria"]) for c in self.db.get_categorias()]
        for texto, id_categoria in opciones:
            boton = QtWidgets.QPushButton(texto)
            boton.setCheckable(True)
            boton.setChecked(id_categoria == 0)
            boton.setProperty("estilo", "chip")
            boton.clicked.connect(lambda _=False, i=id_categoria: self.elegir_categoria(i))
            self.grupo_categorias.addButton(boton)
            self.catLayout.addWidget(boton)
        self.catLayout.addStretch()

    def elegir_categoria(self, id_categoria):
        self.categoria = id_categoria
        self.cargar_catalogo()
        self.txtBuscarProd.setFocus()

    def cargar_clientes(self):
        self.cmbClienteVenta.clear()
        for c in self.db.get_clientes():
            self.cmbClienteVenta.addItem(f"{c['nombre']} ({c['telefono'] or 'S/N'})", c["id_cliente"])

    def nuevo_cliente(self):
        nombre, ok = QInputDialog.getText(self, "Nuevo cliente", "Nombre completo:")
        if not ok or not nombre.strip():
            return
        telefono, _ = QInputDialog.getText(self, "Nuevo cliente", "Teléfono o WhatsApp:")
        correo, _ = QInputDialog.getText(self, "Nuevo cliente", "Correo (opcional):")
        direccion, _ = QInputDialog.getText(self, "Nuevo cliente", "Dirección de entrega:")
        exito, resultado = self.db.agregar_cliente(nombre, telefono, correo, direccion)
        if not exito:
            QMessageBox.warning(self, "No se pudo registrar", str(resultado))
            return
        self.cargar_clientes()
        self.cmbClienteVenta.setCurrentIndex(self.cmbClienteVenta.findData(resultado))

    def leer_busqueda(self):
        texto = self.txtBuscarProd.text()
        coincidencia = PATRON_CANTIDAD.match(texto)
        if coincidencia:
            return int(coincidencia.group(1)), coincidencia.group(2).strip()
        return None, texto.strip()

    def recargar(self):
        self.cargar_catalogo()

    def cargar_catalogo(self, _texto=None):
        _, texto = self.leer_busqueda()
        self.productos = self.db.get_productos(texto, self.categoria or None)
        filas = [[p["codigo_sku"], p["nombre"], p["tono_presentacion"], dinero(p["precio"]), texto_mayoreo(p),
                  "AGOTADO" if p["existencias"] <= 0 else p["existencias"]] for p in self.productos]
        llenar_tabla(self.tblCatalogoPOS, ["SKU", "Producto", "Tono / Presentación", "Precio", "Mayoreo", "Stock"], filas,
                     self.productos, [p["existencias"] <= p["stock_minimo"] for p in self.productos])

    def buscar_y_agregar(self):
        cantidad, texto = self.leer_busqueda()
        if not texto:
            return
        exactos = [p for p in self.productos if p["codigo_sku"].lower() == texto.lower()]
        candidatos = exactos or self.productos
        if len(candidatos) == 1:
            self.agregar(candidatos[0], cantidad or self.spnCantidadVenta.value())
        elif not candidatos:
            self.lblAyuda.setText("No encontré ese producto. Revisa el nombre o el código.")
        else:
            self.lblAyuda.setText(f"{len(candidatos)} productos coinciden. Toca el que quieres agregar.")

    def clic_producto(self, fila, _columna):
        self.agregar(dato_de_fila(self.tblCatalogoPOS, fila), self.spnCantidadVenta.value())

    def agregar(self, producto, cantidad):
        existente = next((i for i in self.carrito if i["id_producto"] == producto["id_producto"]), None)
        total = cantidad + (existente["cantidad"] if existente else 0)
        if producto["existencias"] <= 0:
            QMessageBox.warning(self, "Producto agotado", f"{producto['nombre']} no tiene existencias.")
            return False
        if total > producto["existencias"]:
            QMessageBox.warning(self, "Stock insuficiente", f"Solo quedan {producto['existencias']} piezas de {producto['nombre']}.")
            return False
        precio, tipo = precio_aplicado(producto, total)
        if existente:
            existente.update(cantidad=total, precio_unitario=precio, tipo_precio=tipo, producto=producto)
            indice = self.carrito.index(existente)
        else:
            self.carrito.append({
                "id_producto": producto["id_producto"], "codigo_sku": producto["codigo_sku"], "nombre": producto["nombre"],
                "tono_presentacion": producto["tono_presentacion"], "cantidad": cantidad, "precio_unitario": precio,
                "tipo_precio": tipo, "producto": producto,
            })
            indice = len(self.carrito) - 1
        self.refrescar_carrito(indice)
        aviso = " (precio de mayoreo)" if tipo == "Mayoreo" else ""
        self.lblAyuda.setText(f"Agregado: {cantidad} x {producto['nombre']}{aviso}")
        self.spnCantidadVenta.setValue(1)
        self.txtBuscarProd.clear()
        self.txtBuscarProd.setFocus()
        return True

    def cambiar_cantidad(self, delta):
        if not self.carrito:
            return
        fila = self.tblCarrito.currentRow()
        if fila < 0:
            fila = len(self.carrito) - 1
        item = self.carrito[fila]
        nueva = item["cantidad"] + delta
        if nueva <= 0:
            self.carrito.pop(fila)
            self.refrescar_carrito(min(fila, len(self.carrito) - 1))
            return
        if nueva > item["producto"]["existencias"]:
            QMessageBox.warning(self, "Stock insuficiente", f"Solo quedan {item['producto']['existencias']} piezas.")
            return
        precio, tipo = precio_aplicado(item["producto"], nueva)
        item.update(cantidad=nueva, precio_unitario=precio, tipo_precio=tipo)
        self.refrescar_carrito(fila)

    def quitar_linea(self):
        fila = self.tblCarrito.currentRow()
        if fila < 0 and self.carrito:
            fila = len(self.carrito) - 1
        if fila >= 0:
            self.carrito.pop(fila)
            self.refrescar_carrito(min(fila, len(self.carrito) - 1))

    def cancelar_venta(self):
        if self.carrito and QMessageBox.question(self, "Cancelar venta", "¿Vaciar el ticket actual?") == QMessageBox.StandardButton.Yes:
            self.carrito.clear()
            self.chkEnvioForaneo.setChecked(False)
            self.refrescar_carrito()
            self.txtBuscarProd.setFocus()

    def calcular_totales(self):
        subtotal = sum(i["cantidad"] * i["precio_unitario"] for i in self.carrito)
        envio = 99.0 if (self.chkEnvioForaneo.isChecked() and 0 < subtotal < 900) else 0.0
        return subtotal, envio

    def refrescar_carrito(self, seleccionar=None):
        filas = [[i["cantidad"], f"{i['nombre']} ({i['tono_presentacion']})", dinero(i["precio_unitario"]), i["tipo_precio"],
                  dinero(i["cantidad"] * i["precio_unitario"])] for i in self.carrito]
        llenar_tabla(self.tblCarrito, ["Cant.", "Producto", "Precio", "Tarifa", "Importe"], filas)
        if seleccionar is not None and 0 <= seleccionar < len(self.carrito):
            self.tblCarrito.selectRow(seleccionar)
        subtotal, envio = self.calcular_totales()
        self.lblDesglose.setText(f"Subtotal {dinero(subtotal)}  |  Envío {dinero(envio)}")
        self.lblTotalGrande.setText(dinero(subtotal + envio))
        self.btnCobrar.setEnabled(bool(self.carrito))

    def cobrar(self):
        if not self.carrito:
            return
        subtotal, envio = self.calcular_totales()
        dialogo = CobroDialog(subtotal + envio, self)
        if dialogo.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        cliente = self.cmbClienteVenta.currentText()
        exito, resultado = self.db.registrar_venta(self.cmbClienteVenta.currentData(), self.user["id_usuario"],
                                                   self.carrito, dialogo.forma_pago, envio)
        if not exito:
            QMessageBox.critical(self, "No se pudo cobrar", str(resultado))
            return
        ruta, texto = generar_ticket_archivo(resultado, cliente, self.user["nombre_completo"], dialogo.forma_pago, self.carrito,
                                             envio, resultado["total"], TICKETS_DIR, dialogo.recibido, dialogo.cambio)
        self.carrito.clear()
        self.chkEnvioForaneo.setChecked(False)
        self.refrescar_carrito()
        self.recargar()
        if self.al_vender:
            self.al_vender()
        mensaje = f"Venta {resultado['folio']} registrada.\nTotal: {dinero(resultado['total'])}"
        if dialogo.cambio is not None:
            mensaje += f"\n\nCambio a entregar: {dinero(dialogo.cambio)}"
        caja = QMessageBox(self)
        caja.setIcon(QMessageBox.Icon.Information)
        caja.setWindowTitle("Venta registrada")
        caja.setText(mensaje)
        caja.setInformativeText(f"Ticket guardado en:\n{ruta}")
        caja.setDetailedText(texto)
        caja.exec()
        self.txtBuscarProd.setFocus()

    def corte(self):
        filas = {f["forma_pago"]: f for f in self.db.get_corte(self.user["id_usuario"])}
        lineas = []
        for metodo in ("Efectivo", "Tarjeta", "Transferencia"):
            f = filas.get(metodo)
            lineas.append(f"{metodo}: {dinero(f['total']) if f else '$0.00'}  ({f['tickets'] if f else 0} tickets)")
        total = sum(f["total"] for f in filas.values())
        tickets = sum(f["tickets"] for f in filas.values())
        QMessageBox.information(self, "Corte del turno", f"Ventas de hoy de {self.user['nombre_completo']}\n\n" + "\n".join(lineas) +
                                f"\n\nTotal: {dinero(total)}  ({tickets} tickets)")


class VendedorController(QtWidgets.QMainWindow):
    def __init__(self, db, user, login):
        super().__init__()
        uic.loadUi(os.path.join(UI_DIR, "vendedor.ui"), self)
        self.db = db
        self.user = user
        self.login = login
        for tabla in (self.tblInventarioVendedor, self.tblMisVentas):
            preparar_tabla(tabla)
        self.caja = CajaWidget(db, user, self.cargar_datos)
        self.cajaLayout.addWidget(self.caja)
        self.lblVendedorInfo.setText(f"Vendedor: {user['nombre_completo']}")
        self.lblHorarioVendedor.setText(f"Turno: {user['horario_labor']}")
        self.btnCerrarSesion.clicked.connect(self.cerrar_sesion)
        self.tabWidgetVendedor.currentChanged.connect(self.cambio_de_pestana)
        self.cargar_datos()

    def cambio_de_pestana(self, indice):
        if self.tabWidgetVendedor.widget(indice) is self.tabCaja:
            self.caja.recargar()
            self.caja.txtBuscarProd.setFocus()
        else:
            self.cargar_datos()

    def cerrar_sesion(self):
        if self.caja.carrito and QMessageBox.question(self, "Ticket sin cobrar", "Hay un ticket sin cobrar. ¿Cerrar sesión y descartarlo?") != QMessageBox.StandardButton.Yes:
            return
        self.close()
        self.login.show()

    def cargar_datos(self):
        productos = self.db.get_productos()
        filas = [[p["codigo_sku"], p["nombre"], p["marca"], p["tono_presentacion"], dinero(p["precio"]), texto_mayoreo(p),
                  p["existencias"], p["stock_minimo"], p["fecha_caducidad"] or "N/A"] for p in productos]
        llenar_tabla(self.tblInventarioVendedor, ["SKU", "Producto", "Marca", "Tono", "Precio", "Mayoreo", "Stock", "Mínimo", "Caducidad"],
                     filas, None, [p["existencias"] <= p["stock_minimo"] for p in productos])
        ventas = self.db.get_pedidos(id_usuario=self.user["id_usuario"])
        filas = [[v["folio"], v["fecha"], v["cliente_nombre"], v["forma_pago"], v["estado"], dinero(v["total"])] for v in ventas]
        llenar_tabla(self.tblMisVentas, ["Folio", "Fecha", "Cliente", "Pago", "Estado", "Total"], filas)


class DuenoController(QtWidgets.QMainWindow):
    def __init__(self, db, user, login):
        super().__init__()
        uic.loadUi(os.path.join(UI_DIR, "dueno.ui"), self)
        self.db = db
        self.user = user
        self.login = login
        self.producto_id = None
        self.vendedor_id = None
        for tabla in (self.tblProductosAdmin, self.tblMayoreo, self.tblVendedores, self.tblTicketsAdmin):
            preparar_tabla(tabla)
        self.caja = CajaWidget(db, user, self.refrescar_todo)
        self.cajaLayout.addWidget(self.caja)
        self.tabAdmin.currentChanged.connect(self.cambio_de_pestana)
        self.timeEntrada.setTime(QtCore.QTime(9, 0))
        self.timeSalida.setTime(QtCore.QTime(18, 0))
        self.btnCerrarAdmin.clicked.connect(self.cerrar_sesion)
        self.btnGuardarProd.clicked.connect(self.guardar_producto)
        self.btnEliminarProd.clicked.connect(self.eliminar_producto)
        self.btnNuevoProd.clicked.connect(self.nuevo_producto)
        self.tblProductosAdmin.cellClicked.connect(self.seleccionar_producto)
        self.txtBuscarAdmin.textChanged.connect(self.cargar_productos)
        self.cmbProductoMayoreo.currentIndexChanged.connect(self.mostrar_referencia_mayoreo)
        self.btnGuardarMayoreo.clicked.connect(self.guardar_mayoreo)
        self.btnQuitarMayoreo.clicked.connect(self.quitar_mayoreo)
        self.tblMayoreo.cellClicked.connect(self.seleccionar_mayoreo)
        self.btnAgregarVendedor.clicked.connect(self.registrar_vendedor)
        self.btnActualizarHorario.clicked.connect(self.actualizar_vendedor)
        self.btnEliminarVendedor.clicked.connect(self.eliminar_vendedor)
        self.tblVendedores.cellClicked.connect(self.seleccionar_vendedor)
        self.btnExportarExcel.clicked.connect(self.descargar_excel)
        self.btnCambiarEstadoPedido.clicked.connect(self.cambiar_estado)
        for c in self.db.get_categorias():
            self.cmbCategoriaProd.addItem(c["nombre"], c["id_categoria"])
        for p in self.db.get_proveedores():
            self.cmbProveedorProd.addItem(p["nombre"], p["id_proveedor"])
        self.actualizar_modo()
        self.refrescar_todo()

    def cambio_de_pestana(self, indice):
        if self.tabAdmin.widget(indice) is self.tabCaja:
            self.caja.recargar()
            self.caja.txtBuscarProd.setFocus()

    def cerrar_sesion(self):
        if self.caja.carrito and QMessageBox.question(self, "Ticket sin cobrar", "Hay un ticket sin cobrar. ¿Cerrar sesión y descartarlo?") != QMessageBox.StandardButton.Yes:
            return
        self.close()
        self.login.show()

    def actualizar_modo(self):
        editando = self.producto_id is not None
        if editando:
            self.lblModoProducto.setText(f"Editando: {self.txtNombreProd.text() or 'producto'}. Cambia los datos y presiona Guardar producto.")
        else:
            self.lblModoProducto.setText("Producto nuevo: llena los datos y presiona Guardar producto.")
        self.btnEliminarProd.setEnabled(editando)

    def refrescar_todo(self):
        self.caja.recargar()
        self.cargar_productos()
        self.cargar_combo_mayoreo()
        self.cargar_mayoreo()
        self.cargar_vendedores()
        self.cargar_tickets()

    def cargar_productos(self, _valor=None):
        productos = self.db.get_productos(self.txtBuscarAdmin.text().strip())
        bajos = [p for p in productos if p["existencias"] <= p["stock_minimo"]]
        self.lblAlertaStock.setText(f"{len(bajos)} producto(s) con stock bajo" if bajos else "Inventario en orden")
        filas = [[p["id_producto"], p["codigo_sku"], p["nombre"], p["marca"], p["tono_presentacion"], p["categoria_nombre"],
                  dinero(p["precio_compra"]), dinero(p["precio"]), p["existencias"], p["stock_minimo"], p["fecha_caducidad"] or ""] for p in productos]
        llenar_tabla(self.tblProductosAdmin, ["ID", "SKU", "Nombre", "Marca", "Tono / Pres.", "Categoría", "Compra", "Público", "Stock", "Mín.", "Caducidad"],
                     filas, productos, [p["existencias"] <= p["stock_minimo"] for p in productos])

    def seleccionar_producto(self, fila, _col):
        p = dato_de_fila(self.tblProductosAdmin, fila)
        self.producto_id = p["id_producto"]
        self.txtSku.setText(p["codigo_sku"])
        self.txtNombreProd.setText(p["nombre"])
        self.txtMarca.setText(p["marca"] or "")
        self.txtTono.setText(p["tono_presentacion"] or "")
        self.spnPrecioCompra.setValue(float(p["precio_compra"]))
        self.spnPrecioPublico.setValue(float(p["precio"]))
        self.spnExistencias.setValue(int(p["existencias"]))
        self.spnStockMin.setValue(int(p["stock_minimo"]))
        self.txtCaducidad.setText(p["fecha_caducidad"] or "")
        self.cmbCategoriaProd.setCurrentIndex(max(self.cmbCategoriaProd.findData(p["id_categoria"]), 0))
        self.cmbProveedorProd.setCurrentIndex(max(self.cmbProveedorProd.findData(p["id_proveedor"]), 0))
        self.actualizar_modo()

    def leer_producto(self):
        return {
            "codigo_sku": self.txtSku.text().strip(), "nombre": self.txtNombreProd.text().strip(),
            "marca": self.txtMarca.text().strip() or "Genérica", "tono_presentacion": self.txtTono.text().strip() or "Estándar",
            "precio_compra": self.spnPrecioCompra.value(), "precio": self.spnPrecioPublico.value(),
            "existencias": self.spnExistencias.value(), "stock_minimo": self.spnStockMin.value(),
            "fecha_caducidad": self.txtCaducidad.text().strip(), "id_categoria": self.cmbCategoriaProd.currentData(),
            "id_proveedor": self.cmbProveedorProd.currentData(),
        }

    def validar_producto(self, d):
        if not d["codigo_sku"] or not d["nombre"]:
            QMessageBox.warning(self, "Faltan datos", "Escribe al menos el SKU y el nombre del producto.")
            return False
        if d["precio"] <= 0:
            QMessageBox.warning(self, "Precio inválido", "El precio público debe ser mayor a cero.")
            return False
        if d["fecha_caducidad"]:
            try:
                datetime.strptime(d["fecha_caducidad"], "%Y-%m-%d")
            except ValueError:
                QMessageBox.warning(self, "Fecha inválida", "Escribe la caducidad como AAAA-MM-DD, por ejemplo 2027-12-31.")
                return False
        return True

    def guardar_producto(self):
        d = self.leer_producto()
        if not self.validar_producto(d):
            return
        if self.producto_id:
            exito, mensaje = self.db.actualizar_producto(self.producto_id, d, self.user["id_usuario"])
        else:
            exito, mensaje = self.db.agregar_producto(d, self.user["id_usuario"])
        if not exito:
            QMessageBox.warning(self, "No se pudo guardar", mensaje)
            return
        if not self.producto_id:
            self.nuevo_producto()
        self.refrescar_todo()
        QMessageBox.information(self, "Productos", mensaje)

    def eliminar_producto(self):
        if not self.producto_id:
            QMessageBox.information(self, "Elige un producto", "Haz clic en el producto de la tabla que quieres quitar.")
            return
        if QMessageBox.question(self, "Confirmar", "¿Quitar este producto del catálogo activo?") == QMessageBox.StandardButton.Yes:
            self.db.eliminar_producto(self.producto_id)
            self.nuevo_producto()
            self.refrescar_todo()

    def nuevo_producto(self):
        self.producto_id = None
        self.tblProductosAdmin.clearSelection()
        for campo in (self.txtSku, self.txtNombreProd, self.txtMarca, self.txtTono, self.txtCaducidad):
            campo.clear()
        for campo in (self.spnPrecioCompra, self.spnPrecioPublico, self.spnExistencias):
            campo.setValue(0)
        self.spnStockMin.setValue(5)
        self.actualizar_modo()

    def cargar_combo_mayoreo(self):
        actual = self.cmbProductoMayoreo.currentData()
        self.cmbProductoMayoreo.blockSignals(True)
        self.cmbProductoMayoreo.clear()
        for p in self.db.get_productos():
            self.cmbProductoMayoreo.addItem(f"{p['codigo_sku']} - {p['nombre']} ({p['tono_presentacion']})", p)
        indice = next((i for i in range(self.cmbProductoMayoreo.count()) if actual and self.cmbProductoMayoreo.itemData(i)["id_producto"] == actual["id_producto"]), 0)
        self.cmbProductoMayoreo.setCurrentIndex(indice)
        self.cmbProductoMayoreo.blockSignals(False)
        self.mostrar_referencia_mayoreo()

    def mostrar_referencia_mayoreo(self, _indice=None):
        p = self.cmbProductoMayoreo.currentData()
        if p:
            self.lblInfoMayoreo.setText(f"Público {dinero(p['precio'])}  |  Compra {dinero(p['precio_compra'])}")
        else:
            self.lblInfoMayoreo.setText("No hay productos")

    def cargar_mayoreo(self):
        lista = self.db.get_mayoreo()
        filas = [[m["id_producto"], m["codigo_sku"], m["nombre"], m["tono_presentacion"], m["cantidad_minima"], dinero(m["precio"]),
                  dinero(m["precio_mayoreo"]), dinero(m["precio"] - m["precio_mayoreo"]), m["existencias"]] for m in lista]
        llenar_tabla(self.tblMayoreo, ["ID", "SKU", "Producto", "Tono / Pres.", "Desde (pzas)", "Público", "Mayoreo", "Ahorro por pieza", "Stock"], filas, lista)

    def seleccionar_mayoreo(self, fila, _col):
        m = dato_de_fila(self.tblMayoreo, fila)
        for i in range(self.cmbProductoMayoreo.count()):
            if self.cmbProductoMayoreo.itemData(i)["id_producto"] == m["id_producto"]:
                self.cmbProductoMayoreo.setCurrentIndex(i)
        self.spnPrecioMayoreoNuevo.setValue(float(m["precio_mayoreo"]))
        self.spnCantMinMayoreo.setValue(int(m["cantidad_minima"]))

    def guardar_mayoreo(self):
        p = self.cmbProductoMayoreo.currentData()
        if not p:
            QMessageBox.information(self, "Sin productos", "Primero agrega productos al catálogo.")
            return
        precio = self.spnPrecioMayoreoNuevo.value()
        if precio <= 0 or precio >= p["precio"]:
            QMessageBox.warning(self, "Precio inválido", f"El precio de mayoreo debe ser mayor a cero y menor al precio público ({dinero(p['precio'])}).")
            return
        if precio < p["precio_compra"] and QMessageBox.question(
                self, "Precio bajo el costo", "El precio de mayoreo es menor al precio de compra. ¿Guardarlo de todos modos?") != QMessageBox.StandardButton.Yes:
            return
        self.db.guardar_mayoreo(p["id_producto"], precio, self.spnCantMinMayoreo.value())
        self.refrescar_todo()

    def quitar_mayoreo(self):
        p = self.cmbProductoMayoreo.currentData()
        if p and QMessageBox.question(self, "Confirmar", "¿Quitar este producto de mayoreo? Seguirá en el catálogo de menudeo.") == QMessageBox.StandardButton.Yes:
            self.db.quitar_mayoreo(p["id_producto"])
            self.refrescar_todo()

    def cargar_vendedores(self):
        vendedores = self.db.get_todos_vendedores()
        filas = [[v["id_usuario"], v["nombre_completo"], v["usuario"], v["horario_labor"]] for v in vendedores]
        llenar_tabla(self.tblVendedores, ["ID", "Nombre completo", "Usuario", "Horario de labor"], filas, vendedores)

    def seleccionar_vendedor(self, fila, _col):
        v = dato_de_fila(self.tblVendedores, fila)
        self.vendedor_id = v["id_usuario"]
        self.txtNombreVendedor.setText(v["nombre_completo"])
        self.txtUserVendedor.setText(v["usuario"])
        self.txtPassVendedor.clear()
        partes = v["horario_labor"].rsplit(" ", 3)
        if len(partes) == 4:
            self.cmbDiasLabor.setCurrentIndex(max(self.cmbDiasLabor.findText(partes[0]), 0))
            self.timeEntrada.setTime(QtCore.QTime.fromString(partes[1], "HH:mm"))
            self.timeSalida.setTime(QtCore.QTime.fromString(partes[3], "HH:mm"))

    def texto_horario(self):
        return f"{self.cmbDiasLabor.currentText()} {self.timeEntrada.time().toString('HH:mm')} - {self.timeSalida.time().toString('HH:mm')}"

    def registrar_vendedor(self):
        nombre = self.txtNombreVendedor.text().strip()
        usuario = self.txtUserVendedor.text().strip()
        clave = self.txtPassVendedor.text().strip()
        if not nombre or not usuario or not clave:
            QMessageBox.warning(self, "Faltan datos", "Completa nombre, usuario y contraseña.")
            return
        if self.timeSalida.time() <= self.timeEntrada.time():
            QMessageBox.warning(self, "Horario inválido", "La hora de salida debe ser después de la entrada.")
            return
        exito, mensaje = self.db.crear_vendedor(nombre, usuario, clave, self.texto_horario())
        if exito:
            for campo in (self.txtNombreVendedor, self.txtUserVendedor, self.txtPassVendedor):
                campo.clear()
            self.cargar_vendedores()
            QMessageBox.information(self, "Vendedores", f"{mensaje}\n{self.texto_horario()}")
        else:
            QMessageBox.warning(self, "No se pudo registrar", mensaje)

    def actualizar_vendedor(self):
        if not self.vendedor_id:
            QMessageBox.information(self, "Elige un vendedor", "Selecciona un vendedor de la tabla.")
            return
        self.db.actualizar_vendedor(self.vendedor_id, self.texto_horario(), self.txtPassVendedor.text())
        self.txtPassVendedor.clear()
        self.cargar_vendedores()
        QMessageBox.information(self, "Vendedores", f"Horario guardado: {self.texto_horario()}")

    def eliminar_vendedor(self):
        if self.vendedor_id and QMessageBox.question(self, "Confirmar", "¿Dar de baja a este vendedor?") == QMessageBox.StandardButton.Yes:
            self.db.eliminar_vendedor(self.vendedor_id)
            self.vendedor_id = None
            self.cargar_vendedores()

    def descargar_excel(self):
        periodo = self.cmbPeriodoReporte.currentText()
        os.makedirs(EXPORTS_DIR, exist_ok=True)
        sugerido = os.path.join(EXPORTS_DIR, f"Reporte_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx")
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar reporte", sugerido, "Excel (*.xlsx)")
        if ruta:
            generar_reporte_excel(self.db, periodo, ruta)
            QMessageBox.information(self, "Reporte listo", f"Excel guardado en:\n{ruta}")

    def cargar_tickets(self):
        pedidos = self.db.get_pedidos()
        validos = [p for p in pedidos if p["estado"] != "Cancelado"]
        self.lblKpisAdmin.setText(f"Ventas válidas: {dinero(sum(p['total'] for p in validos))} MXN   |   Tickets válidos: {len(validos)}   |   Cancelados: {len(pedidos) - len(validos)}")
        filas = [[p["id_pedido"], p["folio"], p["fecha"], p["cliente_nombre"], p["vendedor_nombre"], p["forma_pago"], p["estado"],
                  dinero(p["costo_envio"]), dinero(p["total"])] for p in pedidos]
        llenar_tabla(self.tblTicketsAdmin, ["ID", "Folio", "Fecha", "Cliente", "Vendedor", "Pago", "Estado", "Envío", "Total"], filas, pedidos,
                     [p["estado"] == "Cancelado" for p in pedidos])

    def cambiar_estado(self):
        fila = self.tblTicketsAdmin.currentRow()
        if fila < 0:
            QMessageBox.information(self, "Elige un ticket", "Selecciona un ticket de la tabla.")
            return
        pedido = dato_de_fila(self.tblTicketsAdmin, fila)
        nuevo = self.cmbNuevoEstadoPedido.currentText()
        if nuevo == "Cancelado" and QMessageBox.question(
                self, "Cancelar ticket", "Se regresarán las piezas al inventario y no podrás revertirlo. ¿Continuar?") != QMessageBox.StandardButton.Yes:
            return
        exito, mensaje = self.db.cambiar_estado_pedido(pedido["id_pedido"], nuevo, self.user["id_usuario"])
        if exito:
            self.refrescar_todo()
        QMessageBox.information(self, "Tickets", mensaje) if exito else QMessageBox.warning(self, "Tickets", mensaje)




def aplicar_tema_claro(app):
    app.setStyle("Fusion")
    paleta = QtGui.QPalette()
    claro = QtGui.QColor("#FFFFFF")
    texto = QtGui.QColor("#1F1B2E")
    morado = QtGui.QColor("#7C3AED")
    for rol, color in (
        (QtGui.QPalette.ColorRole.Window, claro), (QtGui.QPalette.ColorRole.Base, claro), (QtGui.QPalette.ColorRole.AlternateBase, QtGui.QColor("#FAF8FF")),
        (QtGui.QPalette.ColorRole.Text, texto), (QtGui.QPalette.ColorRole.WindowText, texto), (QtGui.QPalette.ColorRole.ButtonText, texto),
        (QtGui.QPalette.ColorRole.Button, claro), (QtGui.QPalette.ColorRole.ToolTipBase, claro), (QtGui.QPalette.ColorRole.ToolTipText, texto),
        (QtGui.QPalette.ColorRole.Highlight, morado), (QtGui.QPalette.ColorRole.HighlightedText, claro),
        (QtGui.QPalette.ColorRole.PlaceholderText, QtGui.QColor("#8B86A3")),
    ):
        paleta.setColor(rol, color)
    app.setPalette(paleta)


def main():
    app = QtWidgets.QApplication(sys.argv)
    aplicar_tema_claro(app)
    db = DatabaseManager()
    login = LoginController(db)
    login.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
