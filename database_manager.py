import os
import sqlite3
import hashlib
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "database", "negocio_belleza.db")


def hash_pass(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def ahora():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def filtro_fecha(dias, campo):
    if dias is None:
        return "", []
    if dias == 0:
        return f" AND DATE({campo}) = ?", [datetime.now().strftime("%Y-%m-%d")]
    desde = (datetime.now() - timedelta(days=dias)).strftime("%Y-%m-%d 00:00:00")
    return f" AND {campo} >= ?", [desde]


ESQUEMA = """
CREATE TABLE IF NOT EXISTS categorias (
    id_categoria INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL UNIQUE,
    descripcion TEXT
);
CREATE TABLE IF NOT EXISTS proveedores (
    id_proveedor INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    telefono TEXT,
    correo TEXT,
    direccion TEXT
);
CREATE TABLE IF NOT EXISTS productos (
    id_producto INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo_sku TEXT NOT NULL UNIQUE,
    nombre TEXT NOT NULL,
    marca TEXT NOT NULL DEFAULT 'Genérica',
    tono_presentacion TEXT NOT NULL DEFAULT 'Estándar',
    descripcion TEXT,
    precio_compra REAL NOT NULL DEFAULT 0 CHECK (precio_compra >= 0),
    precio REAL NOT NULL CHECK (precio >= 0),
    existencias INTEGER NOT NULL DEFAULT 0 CHECK (existencias >= 0),
    stock_minimo INTEGER NOT NULL DEFAULT 5,
    fecha_caducidad TEXT,
    id_categoria INTEGER NOT NULL,
    id_proveedor INTEGER NOT NULL,
    activo INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (id_categoria) REFERENCES categorias(id_categoria),
    FOREIGN KEY (id_proveedor) REFERENCES proveedores(id_proveedor)
);
CREATE TABLE IF NOT EXISTS productos_mayoreo (
    id_mayoreo INTEGER PRIMARY KEY AUTOINCREMENT,
    id_producto INTEGER NOT NULL UNIQUE,
    precio_mayoreo REAL NOT NULL CHECK (precio_mayoreo >= 0),
    cantidad_minima INTEGER NOT NULL DEFAULT 6 CHECK (cantidad_minima > 1),
    activo INTEGER NOT NULL DEFAULT 1,
    fecha_alta TEXT NOT NULL,
    FOREIGN KEY (id_producto) REFERENCES productos(id_producto) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS clientes (
    id_cliente INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    telefono TEXT,
    correo TEXT UNIQUE,
    direccion TEXT
);
CREATE TABLE IF NOT EXISTS usuarios (
    id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre_completo TEXT NOT NULL,
    usuario TEXT NOT NULL UNIQUE,
    contrasena TEXT NOT NULL,
    rol TEXT NOT NULL DEFAULT 'VENDEDOR' CHECK (rol IN ('DUENO', 'VENDEDOR')),
    horario_labor TEXT NOT NULL DEFAULT 'Lunes a Sábado 09:00 - 18:00',
    activo INTEGER NOT NULL DEFAULT 1,
    fecha_registro TEXT
);
CREATE TABLE IF NOT EXISTS pedidos (
    id_pedido INTEGER PRIMARY KEY AUTOINCREMENT,
    folio TEXT NOT NULL UNIQUE,
    id_cliente INTEGER NOT NULL,
    id_usuario INTEGER NOT NULL,
    fecha TEXT NOT NULL,
    estado TEXT NOT NULL DEFAULT 'Pagado',
    forma_pago TEXT NOT NULL,
    costo_envio REAL NOT NULL DEFAULT 0,
    total REAL NOT NULL DEFAULT 0,
    FOREIGN KEY (id_cliente) REFERENCES clientes(id_cliente),
    FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario)
);
CREATE TABLE IF NOT EXISTS detalle_pedidos (
    id_detalle INTEGER PRIMARY KEY AUTOINCREMENT,
    id_pedido INTEGER NOT NULL,
    id_producto INTEGER NOT NULL,
    tipo_venta TEXT NOT NULL DEFAULT 'Menudeo' CHECK (tipo_venta IN ('Menudeo', 'Mayoreo')),
    cantidad INTEGER NOT NULL CHECK (cantidad > 0),
    precio_unitario REAL NOT NULL,
    subtotal REAL NOT NULL,
    FOREIGN KEY (id_pedido) REFERENCES pedidos(id_pedido) ON DELETE CASCADE,
    FOREIGN KEY (id_producto) REFERENCES productos(id_producto)
);
CREATE TABLE IF NOT EXISTS movimientos_inventario (
    id_movimiento INTEGER PRIMARY KEY AUTOINCREMENT,
    id_producto INTEGER NOT NULL,
    id_usuario INTEGER NOT NULL,
    tipo TEXT NOT NULL,
    cantidad INTEGER NOT NULL,
    motivo TEXT,
    fecha TEXT NOT NULL,
    FOREIGN KEY (id_producto) REFERENCES productos(id_producto),
    FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario)
);
"""


class DatabaseManager:
    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self.migrar_si_es_version_anterior()
        self.init_db()

    def conexion(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def migrar_si_es_version_anterior(self):
        if not os.path.exists(self.db_path):
            return
        conn = sqlite3.connect(self.db_path)
        columnas = [r[1] for r in conn.execute("PRAGMA table_info(productos)").fetchall()]
        conn.close()
        if "precio_mayoreo" in columnas:
            respaldo = self.db_path + ".anterior"
            if os.path.exists(respaldo):
                os.remove(respaldo)
            os.replace(self.db_path, respaldo)

    def init_db(self):
        conn = self.conexion()
        cur = conn.cursor()
        cur.executescript(ESQUEMA)
        if cur.execute("SELECT COUNT(*) FROM categorias").fetchone()[0] == 0:
            self.cargar_datos_iniciales(cur)
        conn.commit()
        conn.close()

    def cargar_datos_iniciales(self, cur):
        cur.executemany("INSERT INTO categorias (nombre, descripcion) VALUES (?, ?)", [
            ("Maquillaje", "Bases, labiales, sombras, rímel y rubores"),
            ("Cuidado de la piel", "Cremas, limpiadores, bloqueadores solares y serums"),
            ("Cabello", "Shampoo, tratamientos y tintes"),
            ("Accesorios", "Brochas, esponjas y organizadores"),
        ])
        cur.executemany("INSERT INTO proveedores (nombre, telefono, correo, direccion) VALUES (?, ?, ?, ?)", [
            ("Distribuidora Bella", "7711234567", "ventas@bella.com", "Pachuca, Hgo."),
            ("Cosméticos del Centro", "7717654321", "contacto@cdc.com", "Pachuca, Hgo."),
        ])
        cur.executemany(
            "INSERT INTO usuarios (nombre_completo, usuario, contrasena, rol, horario_labor, fecha_registro) VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("Dueño Administrador", "admin", hash_pass("admin123"), "DUENO", "Lunes a Sábado 08:00 - 20:00", ahora()),
                ("Sofía Martínez", "sofia", hash_pass("1234"), "VENDEDOR", "Lunes a Viernes 09:00 - 17:00", ahora()),
                ("Valeria Gómez", "valeria", hash_pass("1234"), "VENDEDOR", "Martes a Sábado 12:00 - 20:00", ahora()),
            ],
        )
        cur.executemany(
            "INSERT INTO productos (codigo_sku, nombre, marca, tono_presentacion, descripcion, precio_compra, precio, existencias, stock_minimo, fecha_caducidad, id_categoria, id_proveedor) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                ("MAQ-001", "Labial mate rojo", "BellaPro", "Rojo Carmín", "Labial de larga duración", 65.0, 120.0, 40, 8, "2027-08-15", 1, 1),
                ("SKI-001", "Crema hidratante", "DermaGlow", "50 ml", "Crema facial con ácido hialurónico", 105.0, 185.5, 25, 5, "2027-03-10", 2, 2),
                ("CAB-001", "Shampoo reparador", "SilkHair", "400 ml", "Shampoo con keratina", 52.0, 95.0, 60, 10, "2028-01-20", 3, 1),
                ("SKI-002", "Bloqueador solar FPS 50+", "SunCare", "50 ml Toque Seco", "Protector facial sin brillo", 130.0, 240.0, 4, 6, "2026-12-30", 2, 2),
            ],
        )
        cur.executemany(
            "INSERT INTO productos_mayoreo (id_producto, precio_mayoreo, cantidad_minima, fecha_alta) VALUES (?, ?, ?, ?)",
            [(1, 95.0, 6, ahora()), (2, 155.0, 6, ahora()), (3, 78.0, 12, ahora())],
        )
        cur.executemany("INSERT INTO clientes (nombre, telefono, correo, direccion) VALUES (?, ?, ?, ?)", [
            ("Mostrador / Venta General", "0000000000", "mostrador@tienda.com", "Local Físico"),
            ("Ana López", "7711112233", "ana@mail.com", "Col. Centro, Pachuca"),
            ("María Pérez", "7714445566", "maria@mail.com", "Zona Plateada, Pachuca"),
        ])

    def consultar(self, sql, params=()):
        conn = self.conexion()
        filas = conn.execute(sql, params).fetchall()
        conn.close()
        return [dict(f) for f in filas]

    def get_usuarios_por_rol(self, rol):
        return self.consultar("SELECT * FROM usuarios WHERE rol = ? AND activo = 1 ORDER BY nombre_completo", (rol,))

    def autenticar(self, rol, usuario_input, contrasena):
        texto = usuario_input.strip().lower()
        filas = self.consultar(
            "SELECT * FROM usuarios WHERE rol = ? AND activo = 1 AND (LOWER(usuario) = ? OR LOWER(nombre_completo) = ?) AND contrasena = ?",
            (rol, texto, texto, hash_pass(contrasena)),
        )
        return filas[0] if filas else None

    def get_todos_vendedores(self):
        return self.consultar("SELECT * FROM usuarios WHERE rol = 'VENDEDOR' AND activo = 1 ORDER BY id_usuario")

    def crear_vendedor(self, nombre_completo, usuario, contrasena, horario_labor):
        conn = self.conexion()
        try:
            conn.execute(
                "INSERT INTO usuarios (nombre_completo, usuario, contrasena, rol, horario_labor, fecha_registro) VALUES (?, ?, ?, 'VENDEDOR', ?, ?)",
                (nombre_completo.strip(), usuario.strip(), hash_pass(contrasena.strip()), horario_labor.strip(), ahora()),
            )
            conn.commit()
            return True, "Vendedor registrado con su horario."
        except sqlite3.IntegrityError:
            return False, "Ese nombre de usuario ya existe."
        finally:
            conn.close()

    def actualizar_vendedor(self, id_usuario, horario_labor, nueva_contrasena=None):
        conn = self.conexion()
        if nueva_contrasena and nueva_contrasena.strip():
            conn.execute("UPDATE usuarios SET horario_labor = ?, contrasena = ? WHERE id_usuario = ?",
                         (horario_labor.strip(), hash_pass(nueva_contrasena.strip()), id_usuario))
        else:
            conn.execute("UPDATE usuarios SET horario_labor = ? WHERE id_usuario = ?", (horario_labor.strip(), id_usuario))
        conn.commit()
        conn.close()

    def eliminar_vendedor(self, id_usuario):
        conn = self.conexion()
        conn.execute("UPDATE usuarios SET activo = 0 WHERE id_usuario = ?", (id_usuario,))
        conn.commit()
        conn.close()

    def get_categorias(self):
        return self.consultar("SELECT * FROM categorias ORDER BY id_categoria")

    def get_proveedores(self):
        return self.consultar("SELECT * FROM proveedores ORDER BY id_proveedor")

    def get_productos(self, filtro="", id_categoria=None):
        sql = (
            "SELECT p.*, c.nombre AS categoria_nombre, pr.nombre AS proveedor_nombre, "
            "m.precio_mayoreo AS precio_mayoreo, m.cantidad_minima AS cantidad_minima "
            "FROM productos p "
            "JOIN categorias c ON p.id_categoria = c.id_categoria "
            "JOIN proveedores pr ON p.id_proveedor = pr.id_proveedor "
            "LEFT JOIN productos_mayoreo m ON m.id_producto = p.id_producto AND m.activo = 1 "
            "WHERE p.activo = 1"
        )
        params = []
        if filtro:
            sql += " AND (p.nombre LIKE ? OR p.codigo_sku LIKE ? OR p.marca LIKE ? OR p.tono_presentacion LIKE ?)"
            params += [f"%{filtro}%"] * 4
        if id_categoria:
            sql += " AND p.id_categoria = ?"
            params.append(id_categoria)
        sql += " ORDER BY p.id_producto"
        return self.consultar(sql, params)

    def agregar_producto(self, d, id_usuario):
        conn = self.conexion()
        try:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO productos (codigo_sku, nombre, marca, tono_presentacion, precio_compra, precio, existencias, stock_minimo, fecha_caducidad, id_categoria, id_proveedor) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (d["codigo_sku"], d["nombre"], d["marca"], d["tono_presentacion"], d["precio_compra"], d["precio"],
                 d["existencias"], d["stock_minimo"], d["fecha_caducidad"] or None, d["id_categoria"], d["id_proveedor"]),
            )
            if d["existencias"] > 0:
                cur.execute(
                    "INSERT INTO movimientos_inventario (id_producto, id_usuario, tipo, cantidad, motivo, fecha) VALUES (?, ?, 'ENTRADA', ?, 'Alta inicial', ?)",
                    (cur.lastrowid, id_usuario, d["existencias"], ahora()),
                )
            conn.commit()
            return True, "Producto agregado al catálogo."
        except sqlite3.IntegrityError:
            return False, "Ya existe un producto con ese SKU."
        finally:
            conn.close()

    def actualizar_producto(self, id_producto, d, id_usuario):
        conn = self.conexion()
        try:
            cur = conn.cursor()
            anterior = cur.execute("SELECT existencias FROM productos WHERE id_producto = ?", (id_producto,)).fetchone()
            diferencia = d["existencias"] - (anterior["existencias"] if anterior else 0)
            cur.execute(
                "UPDATE productos SET codigo_sku=?, nombre=?, marca=?, tono_presentacion=?, precio_compra=?, precio=?, existencias=?, stock_minimo=?, fecha_caducidad=?, id_categoria=?, id_proveedor=? WHERE id_producto=?",
                (d["codigo_sku"], d["nombre"], d["marca"], d["tono_presentacion"], d["precio_compra"], d["precio"],
                 d["existencias"], d["stock_minimo"], d["fecha_caducidad"] or None, d["id_categoria"], d["id_proveedor"], id_producto),
            )
            if diferencia != 0:
                cur.execute(
                    "INSERT INTO movimientos_inventario (id_producto, id_usuario, tipo, cantidad, motivo, fecha) VALUES (?, ?, ?, ?, 'Ajuste del dueño', ?)",
                    (id_producto, id_usuario, "ENTRADA" if diferencia > 0 else "AJUSTE", abs(diferencia), ahora()),
                )
            conn.commit()
            return True, "Producto actualizado."
        except sqlite3.IntegrityError:
            return False, "Ya existe otro producto con ese SKU."
        finally:
            conn.close()

    def eliminar_producto(self, id_producto):
        conn = self.conexion()
        conn.execute("UPDATE productos SET activo = 0 WHERE id_producto = ?", (id_producto,))
        conn.execute("UPDATE productos_mayoreo SET activo = 0 WHERE id_producto = ?", (id_producto,))
        conn.commit()
        conn.close()

    def get_mayoreo(self):
        return self.consultar(
            "SELECT m.*, p.codigo_sku, p.nombre, p.marca, p.tono_presentacion, p.precio, p.precio_compra, p.existencias "
            "FROM productos_mayoreo m JOIN productos p ON m.id_producto = p.id_producto "
            "WHERE m.activo = 1 AND p.activo = 1 ORDER BY m.id_mayoreo"
        )

    def guardar_mayoreo(self, id_producto, precio_mayoreo, cantidad_minima):
        conn = self.conexion()
        existe = conn.execute("SELECT id_mayoreo FROM productos_mayoreo WHERE id_producto = ?", (id_producto,)).fetchone()
        if existe:
            conn.execute("UPDATE productos_mayoreo SET precio_mayoreo = ?, cantidad_minima = ?, activo = 1 WHERE id_producto = ?",
                         (precio_mayoreo, cantidad_minima, id_producto))
        else:
            conn.execute("INSERT INTO productos_mayoreo (id_producto, precio_mayoreo, cantidad_minima, fecha_alta) VALUES (?, ?, ?, ?)",
                         (id_producto, precio_mayoreo, cantidad_minima, ahora()))
        conn.commit()
        conn.close()

    def quitar_mayoreo(self, id_producto):
        conn = self.conexion()
        conn.execute("UPDATE productos_mayoreo SET activo = 0 WHERE id_producto = ?", (id_producto,))
        conn.commit()
        conn.close()

    def get_clientes(self):
        return self.consultar("SELECT * FROM clientes ORDER BY id_cliente")

    def agregar_cliente(self, nombre, telefono, correo, direccion):
        conn = self.conexion()
        try:
            cur = conn.cursor()
            cur.execute("INSERT INTO clientes (nombre, telefono, correo, direccion) VALUES (?, ?, ?, ?)",
                        (nombre.strip(), telefono.strip(), correo.strip() or None, direccion.strip()))
            conn.commit()
            return True, cur.lastrowid
        except sqlite3.IntegrityError:
            return False, "Ya existe un cliente con ese correo."
        finally:
            conn.close()

    def registrar_venta(self, id_cliente, id_usuario, items, forma_pago, costo_envio=0.0):
        conn = self.conexion()
        cur = conn.cursor()
        try:
            for it in items:
                fila = cur.execute("SELECT nombre, existencias FROM productos WHERE id_producto = ?", (it["id_producto"],)).fetchone()
                if not fila or fila["existencias"] < it["cantidad"]:
                    return False, f"Stock insuficiente para {fila['nombre'] if fila else 'el producto'}."
            fecha = ahora()
            total = sum(it["cantidad"] * it["precio_unitario"] for it in items) + costo_envio
            cur.execute(
                "INSERT INTO pedidos (folio, id_cliente, id_usuario, fecha, estado, forma_pago, costo_envio, total) VALUES ('TEMP', ?, ?, ?, 'Pagado', ?, ?, ?)",
                (id_cliente, id_usuario, fecha, forma_pago, costo_envio, total),
            )
            id_pedido = cur.lastrowid
            folio = f"TCK-{datetime.now().strftime('%Y%m%d')}-{id_pedido:04d}"
            cur.execute("UPDATE pedidos SET folio = ? WHERE id_pedido = ?", (folio, id_pedido))
            for it in items:
                cur.execute(
                    "INSERT INTO detalle_pedidos (id_pedido, id_producto, tipo_venta, cantidad, precio_unitario, subtotal) VALUES (?, ?, ?, ?, ?, ?)",
                    (id_pedido, it["id_producto"], it["tipo_precio"], it["cantidad"], it["precio_unitario"], it["cantidad"] * it["precio_unitario"]),
                )
                cur.execute("UPDATE productos SET existencias = existencias - ? WHERE id_producto = ?", (it["cantidad"], it["id_producto"]))
                cur.execute(
                    "INSERT INTO movimientos_inventario (id_producto, id_usuario, tipo, cantidad, motivo, fecha) VALUES (?, ?, 'SALIDA_VENTA', ?, ?, ?)",
                    (it["id_producto"], id_usuario, it["cantidad"], f"Venta {folio}", fecha),
                )
            conn.commit()
            return True, {"id_pedido": id_pedido, "folio": folio, "fecha": fecha, "total": total}
        except Exception as error:
            conn.rollback()
            return False, str(error)
        finally:
            conn.close()

    def get_pedidos(self, id_usuario=None, dias=None):
        sql = (
            "SELECT p.*, c.nombre AS cliente_nombre, u.nombre_completo AS vendedor_nombre "
            "FROM pedidos p JOIN clientes c ON p.id_cliente = c.id_cliente "
            "JOIN usuarios u ON p.id_usuario = u.id_usuario WHERE 1=1"
        )
        params = []
        if id_usuario:
            sql += " AND p.id_usuario = ?"
            params.append(id_usuario)
        extra, p_extra = filtro_fecha(dias, "p.fecha")
        sql += extra + " ORDER BY p.id_pedido DESC"
        return self.consultar(sql, params + p_extra)

    def cambiar_estado_pedido(self, id_pedido, nuevo_estado, id_usuario):
        conn = self.conexion()
        cur = conn.cursor()
        pedido = cur.execute("SELECT * FROM pedidos WHERE id_pedido = ?", (id_pedido,)).fetchone()
        if not pedido:
            conn.close()
            return False, "Pedido no encontrado."
        if pedido["estado"] == "Cancelado":
            conn.close()
            return False, "Un ticket cancelado ya regresó su stock y no se puede modificar."
        if nuevo_estado == "Cancelado":
            for d in cur.execute("SELECT * FROM detalle_pedidos WHERE id_pedido = ?", (id_pedido,)).fetchall():
                cur.execute("UPDATE productos SET existencias = existencias + ? WHERE id_producto = ?", (d["cantidad"], d["id_producto"]))
                cur.execute(
                    "INSERT INTO movimientos_inventario (id_producto, id_usuario, tipo, cantidad, motivo, fecha) VALUES (?, ?, 'DEVOLUCION', ?, ?, ?)",
                    (d["id_producto"], id_usuario, d["cantidad"], f"Cancelación {pedido['folio']}", ahora()),
                )
        cur.execute("UPDATE pedidos SET estado = ? WHERE id_pedido = ?", (nuevo_estado, id_pedido))
        conn.commit()
        conn.close()
        return True, f"Estado actualizado a {nuevo_estado}."

    def get_movimientos(self, dias=None):
        sql = (
            "SELECT m.*, p.codigo_sku, p.nombre AS producto_nombre, u.nombre_completo AS usuario_nombre "
            "FROM movimientos_inventario m JOIN productos p ON m.id_producto = p.id_producto "
            "JOIN usuarios u ON m.id_usuario = u.id_usuario WHERE 1=1"
        )
        extra, params = filtro_fecha(dias, "m.fecha")
        return self.consultar(sql + extra + " ORDER BY m.id_movimiento DESC", params)

    def get_ventas_por_tipo(self, dias=None):
        sql = (
            "SELECT d.tipo_venta AS tipo_venta, COUNT(DISTINCT d.id_pedido) AS tickets, "
            "SUM(d.cantidad) AS piezas, SUM(d.subtotal) AS importe "
            "FROM detalle_pedidos d JOIN pedidos p ON d.id_pedido = p.id_pedido "
            "WHERE p.estado != 'Cancelado'"
        )
        extra, params = filtro_fecha(dias, "p.fecha")
        return self.consultar(sql + extra + " GROUP BY d.tipo_venta", params)

    def get_corte(self, id_usuario, dias=0):
        extra, params = filtro_fecha(dias, "fecha")
        return self.consultar(
            "SELECT forma_pago, COUNT(*) AS tickets, SUM(total) AS total FROM pedidos "
            "WHERE id_usuario = ? AND estado != 'Cancelado'" + extra + " GROUP BY forma_pago",
            [id_usuario] + params,
        )
