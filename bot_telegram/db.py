import sqlite3
import os
from datetime import datetime
from dotenv import load_dotenv

load_dotenv(".env")
GRUPO_COCINA_CHAT_ID = int(os.getenv("GRUPO_COCINA_CHAT_ID"))


def crear_base_datos():
    conn = sqlite3.connect("comandas.db")
    c = conn.cursor()

    c.execute('''
        CREATE TABLE IF NOT EXISTS productos (
            id INTEGER PRIMARY KEY,
            nombre TEXT NOT NULL,
            precio REAL NOT NULL
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS comandas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mesa INTEGER NOT NULL,
            producto_id INTEGER NOT NULL,
            cantidad INTEGER NOT NULL,
            camarero TEXT NOT NULL,
            hora TEXT NOT NULL,
            FOREIGN KEY (producto_id) REFERENCES productos(id)
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS mesas (
            numero INTEGER PRIMARY KEY,
            estado TEXT DEFAULT 'abierta'
        )
    ''')

    conn.commit()
    conn.close()

# Obtener la ID máxima disponible (sin huecos)
def obtener_max_id_producto():
    conn = sqlite3.connect("comandas.db")
    c = conn.cursor()
    c.execute("SELECT MAX(id) FROM productos")
    max_id = c.fetchone()[0]
    conn.close()
    return max_id if max_id is not None else 0

# Asignar la próxima ID disponible (sin huecos)
def asignar_id_producto():
    conn = sqlite3.connect("comandas.db")
    c = conn.cursor()
    c.execute("SELECT id FROM productos ORDER BY id")
    ids = c.fetchall()
    conn.close()

    # Buscamos la primera ID faltante
    for i in range(1, len(ids) + 2):
        if i not in [x[0] for x in ids]:
            return i
    return len(ids) + 1  # Si no hay huecos, asignamos la siguiente ID

def agregar_producto(nombre, precio):
    conn = sqlite3.connect("comandas.db")
    c = conn.cursor()
    nuevo_id = asignar_id_producto()  # Obtener la próxima ID disponible
    c.execute("INSERT INTO productos (id, nombre, precio) VALUES (?, ?, ?)", (nuevo_id, nombre, precio))
    conn.commit()
    conn.close()

def modificar_producto(producto_id, nuevo_nombre, nuevo_precio):
    conn = sqlite3.connect("comandas.db")
    c = conn.cursor()
    c.execute("UPDATE productos SET nombre = ?, precio = ? WHERE id = ?", (nuevo_nombre, nuevo_precio, producto_id))
    conn.commit()
    conn.close()

def borrar_producto_por_id(producto_id):
    conn = sqlite3.connect("comandas.db")
    c = conn.cursor()
    c.execute("DELETE FROM productos WHERE id = ?", (producto_id,))
    conn.commit()
    conn.close()

def obtener_productos():
    conn = sqlite3.connect("comandas.db")
    c = conn.cursor()
    c.execute("SELECT id, nombre, precio FROM productos")
    productos = c.fetchall()
    conn.close()
    return productos

def obtener_producto_por_id(producto_id):
    conn = sqlite3.connect("comandas.db")
    c = conn.cursor()
    c.execute("SELECT id, nombre, precio FROM productos WHERE id = ?", (producto_id,))
    producto = c.fetchone()
    conn.close()
    return producto

def guardar_comanda(mesa, producto_id, cantidad, camarero):
    conn = sqlite3.connect("comandas.db")
    c = conn.cursor()
    hora_actual = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute('''
        INSERT INTO comandas (mesa, producto_id, cantidad, camarero, hora)
        VALUES (?, ?, ?, ?, ?)
    ''', (mesa, producto_id, cantidad, camarero, hora_actual))
    conn.commit()
    conn.close()

def obtener_comandas_por_mesa(mesa):
    conn = sqlite3.connect("comandas.db")
    c = conn.cursor()
    c.execute('''
        SELECT c.id, p.nombre, c.cantidad, p.precio, c.camarero, c.hora
        FROM comandas c
        JOIN productos p ON c.producto_id = p.id
        WHERE c.mesa = ?
    ''', (mesa,))
    comandas = c.fetchall()
    conn.close()
    return comandas

def cerrar_mesa(mesa):
    conn = sqlite3.connect("comandas.db")
    c = conn.cursor()
    c.execute("DELETE FROM comandas WHERE mesa = ?", (mesa,))
    conn.commit()
    conn.close()

def borrar_comanda_por_id(comanda_id):
    conn = sqlite3.connect("comandas.db")
    c = conn.cursor()
    c.execute("DELETE FROM comandas WHERE id = ?", (comanda_id,))
    conn.commit()
    conn.close()

def obtener_comanda_por_id(comanda_id):
    conn = sqlite3.connect("comandas.db")
    c = conn.cursor()
    c.execute("SELECT id, producto_id, cantidad, mesa FROM comandas WHERE id = ?", (comanda_id,))
    comanda = c.fetchone()
    conn.close()
    if comanda:
        nombre = obtener_producto_por_id(comanda[1])[1]
        return (comanda[0], nombre, comanda[2], comanda[3])
    return None

def actualizar_cantidad_comanda(comanda_id, nueva_cantidad):
    conn = sqlite3.connect("comandas.db")
    c = conn.cursor()
    c.execute("UPDATE comandas SET cantidad = ? WHERE id = ?", (nueva_cantidad, comanda_id))
    conn.commit()
    conn.close()

def get_producto_id_por_nombre(nombre):
    conn = sqlite3.connect("comandas.db")
    c = conn.cursor()
    c.execute("SELECT id FROM productos WHERE nombre = ?", (nombre,))
    result = c.fetchone()
    conn.close()
    return result[0] if result else None

