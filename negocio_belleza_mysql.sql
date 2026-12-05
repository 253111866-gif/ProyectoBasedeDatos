DROP DATABASE IF EXISTS negocio_belleza;
CREATE DATABASE negocio_belleza CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE negocio_belleza;

CREATE TABLE categorias (
  id_categoria INT AUTO_INCREMENT PRIMARY KEY,
  nombre       VARCHAR(60) NOT NULL UNIQUE,
  descripcion  VARCHAR(150)
);

CREATE TABLE proveedores (
  id_proveedor INT AUTO_INCREMENT PRIMARY KEY,
  nombre       VARCHAR(80) NOT NULL,
  telefono     VARCHAR(15),
  correo       VARCHAR(80),
  direccion    VARCHAR(120)
);

CREATE TABLE productos (
  id_producto       INT AUTO_INCREMENT PRIMARY KEY,
  codigo_sku        VARCHAR(30) NOT NULL UNIQUE,
  nombre            VARCHAR(80) NOT NULL,
  marca             VARCHAR(50) NOT NULL DEFAULT 'Genérica',
  tono_presentacion VARCHAR(50) NOT NULL DEFAULT 'Estándar',
  descripcion       VARCHAR(150),
  precio_compra     DECIMAL(10,2) NOT NULL DEFAULT 0 CHECK (precio_compra >= 0),
  precio            DECIMAL(10,2) NOT NULL CHECK (precio >= 0),
  existencias       INT NOT NULL DEFAULT 0 CHECK (existencias >= 0),
  stock_minimo      INT NOT NULL DEFAULT 5,
  fecha_caducidad   DATE NULL,
  id_categoria      INT NOT NULL,
  id_proveedor      INT NOT NULL,
  activo            TINYINT(1) NOT NULL DEFAULT 1,
  FOREIGN KEY (id_categoria) REFERENCES categorias(id_categoria),
  FOREIGN KEY (id_proveedor) REFERENCES proveedores(id_proveedor)
);

CREATE TABLE productos_mayoreo (
  id_mayoreo      INT AUTO_INCREMENT PRIMARY KEY,
  id_producto     INT NOT NULL UNIQUE,
  precio_mayoreo  DECIMAL(10,2) NOT NULL CHECK (precio_mayoreo >= 0),
  cantidad_minima INT NOT NULL DEFAULT 6 CHECK (cantidad_minima > 1),
  activo          TINYINT(1) NOT NULL DEFAULT 1,
  fecha_alta      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (id_producto) REFERENCES productos(id_producto) ON DELETE CASCADE
);

CREATE TABLE clientes (
  id_cliente INT AUTO_INCREMENT PRIMARY KEY,
  nombre     VARCHAR(80) NOT NULL,
  telefono   VARCHAR(15),
  correo     VARCHAR(80) UNIQUE,
  direccion  VARCHAR(150)
);

CREATE TABLE usuarios (
  id_usuario      INT AUTO_INCREMENT PRIMARY KEY,
  nombre_completo VARCHAR(100) NOT NULL,
  usuario         VARCHAR(40) NOT NULL UNIQUE,
  contrasena      VARCHAR(128) NOT NULL,
  rol             ENUM('DUENO','VENDEDOR') NOT NULL DEFAULT 'VENDEDOR',
  horario_labor   VARCHAR(120) NOT NULL DEFAULT 'Lunes a Sábado 09:00 - 18:00',
  activo          TINYINT(1) NOT NULL DEFAULT 1,
  fecha_registro  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE pedidos (
  id_pedido   INT AUTO_INCREMENT PRIMARY KEY,
  folio       VARCHAR(30) NOT NULL UNIQUE,
  id_cliente  INT NOT NULL,
  id_usuario  INT NOT NULL,
  fecha       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  estado      ENUM('Pendiente','Pagado','Enviado','Entregado','Cancelado') NOT NULL DEFAULT 'Pagado',
  forma_pago  ENUM('Efectivo','Tarjeta','Transferencia') NOT NULL,
  costo_envio DECIMAL(10,2) NOT NULL DEFAULT 0,
  total       DECIMAL(10,2) NOT NULL DEFAULT 0,
  FOREIGN KEY (id_cliente) REFERENCES clientes(id_cliente),
  FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario)
);

CREATE TABLE detalle_pedidos (
  id_detalle      INT AUTO_INCREMENT PRIMARY KEY,
  id_pedido       INT NOT NULL,
  id_producto     INT NOT NULL,
  tipo_venta      ENUM('Menudeo','Mayoreo') NOT NULL DEFAULT 'Menudeo',
  cantidad        INT NOT NULL CHECK (cantidad > 0),
  precio_unitario DECIMAL(10,2) NOT NULL,
  subtotal        DECIMAL(10,2) AS (cantidad * precio_unitario) STORED,
  FOREIGN KEY (id_pedido)   REFERENCES pedidos(id_pedido) ON DELETE CASCADE,
  FOREIGN KEY (id_producto) REFERENCES productos(id_producto)
);

CREATE TABLE movimientos_inventario (
  id_movimiento INT AUTO_INCREMENT PRIMARY KEY,
  id_producto   INT NOT NULL,
  id_usuario    INT NOT NULL,
  tipo          ENUM('ENTRADA','SALIDA_VENTA','AJUSTE','DEVOLUCION') NOT NULL,
  cantidad      INT NOT NULL,
  motivo        VARCHAR(150),
  fecha         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (id_producto) REFERENCES productos(id_producto),
  FOREIGN KEY (id_usuario)  REFERENCES usuarios(id_usuario)
);

INSERT INTO categorias (nombre, descripcion) VALUES
 ('Maquillaje','Bases, labiales, sombras, rímel y rubores'),
 ('Cuidado de la piel','Cremas, limpiadores, bloqueadores solares y serums'),
 ('Cabello','Shampoo, tratamientos y tintes'),
 ('Accesorios','Brochas, esponjas y organizadores');

INSERT INTO proveedores (nombre, telefono, correo, direccion) VALUES
 ('Distribuidora Bella','7711234567','ventas@bella.com','Pachuca, Hgo.'),
 ('Cosméticos del Centro','7717654321','contacto@cdc.com','Pachuca, Hgo.');

INSERT INTO usuarios (nombre_completo, usuario, contrasena, rol, horario_labor) VALUES
 ('Dueño Administrador','admin',SHA2('admin123',256),'DUENO','Lunes a Sábado 08:00 - 20:00'),
 ('Sofía Martínez','sofia',SHA2('1234',256),'VENDEDOR','Lunes a Viernes 09:00 - 17:00'),
 ('Valeria Gómez','valeria',SHA2('1234',256),'VENDEDOR','Martes a Sábado 12:00 - 20:00');

INSERT INTO productos (codigo_sku, nombre, marca, tono_presentacion, descripcion, precio_compra, precio, existencias, stock_minimo, fecha_caducidad, id_categoria, id_proveedor) VALUES
 ('MAQ-001','Labial mate rojo','BellaPro','Rojo Carmín','Labial de larga duración',65.00,120.00,40,8,'2027-08-15',1,1),
 ('SKI-001','Crema hidratante','DermaGlow','50 ml','Crema facial con ácido hialurónico',105.00,185.50,25,5,'2027-03-10',2,2),
 ('CAB-001','Shampoo reparador','SilkHair','400 ml','Shampoo con keratina',52.00,95.00,60,10,'2028-01-20',3,1),
 ('SKI-002','Bloqueador solar FPS 50+','SunCare','50 ml Toque Seco','Protector facial sin brillo',130.00,240.00,4,6,'2026-12-30',2,2);

INSERT INTO productos_mayoreo (id_producto, precio_mayoreo, cantidad_minima) VALUES
 (1,95.00,6),
 (2,155.00,6),
 (3,78.00,12);

INSERT INTO clientes (nombre, telefono, correo, direccion) VALUES
 ('Mostrador / Venta General','0000000000','mostrador@tienda.com','Local Físico'),
 ('Ana López','7711112233','ana@mail.com','Col. Centro, Pachuca'),
 ('María Pérez','7714445566','maria@mail.com','Zona Plateada, Pachuca');
