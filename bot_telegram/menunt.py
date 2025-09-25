import logging
import os
from datetime import datetime
from telegram import BotCommand
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update

from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters
)
from db import (
    obtener_productos,
    obtener_producto_por_id,
    agregar_producto,
    modificar_producto,
    borrar_producto_por_id,
    guardar_comanda,
    obtener_comandas_por_mesa,
    obtener_comanda_por_id,
    borrar_comanda_por_id,
    cerrar_mesa,
    actualizar_cantidad_comanda,
    get_producto_id_por_nombre
)

from dotenv import load_dotenv

NUM_MESAS = 14  # Número total de mesas (ajustable)

# Cargar variables de entorno
load_dotenv(".env")
TOKEN = os.getenv("BOT_TOKEN")
GRUPO_COCINA_CHAT_ID = int(os.getenv("GRUPO_COCINA_CHAT_ID"))


# Configuración de logs
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Comandos equivalentes a botones
async def ver_carta_cmd(update, context):
    await mostrar_carta(update.message)

async def tomar_nota_cmd(update, context):
    await tomar_nota(update.message, context)

async def ver_mesas_cmd(update, context):
    await ver_mesas(update.message, context)

# Start command
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("Ver Carta", callback_data="ver_carta")],
        [InlineKeyboardButton("Tomar Nota", callback_data="tomar_nota")],
        [InlineKeyboardButton("Ver Mesas", callback_data="ver_mesas")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("¡Hola! Elige una opción:", reply_markup=reply_markup)

# Botón de interacción
async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    user_id = query.from_user.id

    user_data = context.user_data
    user_data.setdefault("comanda", [])

    if data == "ver_carta":
        await mostrar_carta(query)
    elif data == "tomar_nota":
        await tomar_nota(query, context)
    elif data == "ver_mesas":
        await ver_mesas(query, context)
    elif data == "modificar_menu":
        await mostrar_menu_para_modificar(query)
    elif data.startswith("mod_") and data.count("_") == 1 and data.split("_")[1].isdigit():
        prod_id = int(data.split("_")[1])
        producto = obtener_producto_por_id(prod_id)
        user_data["accion"] = "modificar"
        user_data["producto_id"] = prod_id
        await query.message.reply_text(
            f"Producto: {producto[1]} ({producto[2]}€)\n"
            "Envia el nuevo nombre y precio separados por coma. Ej: Pizza, 9.5"
        )
    elif data == "añadir_producto":
        user_data["accion"] = "añadir"
        await query.message.reply_text("Envía el nuevo producto: Nombre, Precio")
    elif data == "borrar_menu":
        await mostrar_carta_con_borrar(query)
    elif data.startswith("borrar_"):
        prod_id = int(data.split("_")[1])
        producto = obtener_producto_por_id(prod_id)
        keyboard = [
            [InlineKeyboardButton("✅ Confirmar", callback_data=f"confirmar_borrado_{prod_id}"),
             InlineKeyboardButton("❌ Cancelar", callback_data="cancelar")]
        ]
        await query.message.reply_text(
            f"¿Seguro que deseas borrar '{producto[1]}'?",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    elif data.startswith("confirmar_borrado_"):
        prod_id = int(data.split("_")[2])
        borrar_producto_por_id(prod_id)
        await query.message.reply_text("Producto borrado.")
        await start(query, context)
    elif data == "cancelar":
        await query.message.reply_text("Acción cancelada.")
    elif data == "volver_al_menu":
        await start(query, context)
    elif data.startswith("mesa_"):
        mesa = int(data.split("_")[1])
        user_data["accion"] = "tomar_pedido"
        user_data["mesa"] = mesa
        user_data["comanda"] = []
        await mostrar_productos_para_pedido(query, user_data)

    elif data == "confirmar_pedido":
        if user_data.get("comanda"):
            mesa = user_data.get("mesa")
            camarero = query.from_user.first_name
            comanda = user_data["comanda"]

        # ⚠️ Chequear si ya existía comanda para esta mesa
            comandas_previas = obtener_comandas_por_mesa(mesa)
            es_actualizacion = len(comandas_previas) > 0

        # Guardar nueva comanda en base de datos
            for item in comanda:
                guardar_comanda(mesa, item["producto_id"], item["cantidad"], camarero)

        # Enviar mensaje a cocina con cabecera adecuada
            await enviar_comanda_a_grupo(context, mesa, camarero, comanda, actualizacion=es_actualizacion)

            await query.message.reply_text("✅ Comanda guardada y enviada a cocina.")
        else:
            await query.message.reply_text("No hay productos.")

        user_data.clear()
        await start(query, context)

    elif data == "cancelar_pedido":
        user_data.clear()
        await query.message.reply_text("Pedido cancelado.")
        await start(query, context)

    elif data.startswith("modificar_mesa_"):
        mesa = int(data.split("_")[2])
        comandas = obtener_comandas_por_mesa(mesa)

        if not comandas:
            await query.message.reply_text(f"La mesa {mesa} no tiene productos para modificar.")
            return

        mensaje = f"✏️ *Editar productos en Mesa {mesa}:*\n"
        keyboard = []
        for comanda in comandas:
            comanda_id = comanda[0]
            producto = comanda[1]
            cantidad = comanda[2]
            keyboard.append([InlineKeyboardButton(f"🧮 Editar {cantidad} x {producto}", callback_data=f"editar_comanda_{comanda_id}")])
            mensaje += f"- {cantidad} x {producto}\n"

        keyboard.append([InlineKeyboardButton("🔙 Volver a Mesas", callback_data="ver_mesas")])
        await query.message.reply_text(mensaje, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("editar_comanda_"):
        comanda_id = int(data.split("_")[2])
        context.user_data["editar_comanda_id"] = comanda_id
        producto = obtener_comanda_por_id(comanda_id)
        if producto:
            await query.message.reply_text(f"¿Cuántas unidades de '{producto[1]}' deseas eliminar?")
        else:
            await query.message.reply_text("❌ No se encontró la comanda.")

    elif data.startswith("confirmar_cierre_"):
        mesa = int(data.split("_")[2])
        cerrar_mesa(mesa)
        await query.message.reply_text(f"✅ Mesa {mesa} ha sido cerrada.")
        await ver_mesas(query, context)
        return

    elif data.startswith("borrar_comanda_"):
        comanda_id = int(data.split("_")[2])
        borrar_comanda_por_id(comanda_id)
        await query.message.reply_text("🗑️ Producto eliminado de la mesa.")
        await ver_mesas(query, context)

    elif data.startswith("mod_com_"):
        index = int(data.split("_")[2])
        if 0 <= index < len(user_data["comanda"]):
            prod_id = user_data["comanda"][index]["producto_id"]
            user_data["producto_seleccionado"] = prod_id
            user_data["edit_index"] = index
            producto = obtener_producto_por_id(prod_id)
            await query.message.reply_text(f"✏️ ¿Cuántas unidades deseas para '{producto[1]}'?")

    elif data.startswith("del_com_"):
        index = int(data.split("_")[2])
        if 0 <= index < len(user_data["comanda"]):
            eliminado = user_data["comanda"].pop(index)
            producto = obtener_producto_por_id(eliminado["producto_id"])
            await query.message.reply_text(f"🗑️ Eliminado: {producto[1]}")
            await mostrar_productos_para_pedido(query, user_data)

    elif data.startswith("pedido_"):
        prod_id = int(data.split("_")[1])
        producto = obtener_producto_por_id(prod_id)
        if producto:
            if "accion" not in user_data:
                user_data["accion"] = "tomar_pedido"
                user_data["mesa"] = 0
                user_data["comanda"] = []
            user_data["producto_seleccionado"] = prod_id
            await query.message.reply_text(f"¿Cuántas unidades de '{producto[1]}'?")

# Gestión de mensajes
    
async def mensaje(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_data = context.user_data
    camarero = update.message.from_user.first_name 
    
    if "editar_comanda_id" in user_data:
        try:
            cantidad_a_eliminar = int(update.message.text.strip())
            comanda_id = user_data["editar_comanda_id"]
            comanda = obtener_comanda_por_id(comanda_id)
            cantidad_actual = comanda[2]
            mesa_id = comanda[3]

            if cantidad_a_eliminar >= cantidad_actual:
                borrar_comanda_por_id(comanda_id)
                await update.message.reply_text(f"🗑️ Se eliminaron todas las unidades de {comanda[1]}.")
            else:
                nueva_cantidad = cantidad_actual - cantidad_a_eliminar
                actualizar_cantidad_comanda(comanda_id, nueva_cantidad)
                await update.message.reply_text(f"✏️ Se eliminaron {cantidad_a_eliminar}. Quedan {nueva_cantidad} x {comanda[1]}.")

            del user_data["editar_comanda_id"]

        # Obtener comanda actualizada y reenviar
            comandas_actualizadas = obtener_comandas_por_mesa(mesa_id)

            comanda_data = []
            for c in comandas_actualizadas:
                nombre_producto = c[1]
                cantidad = c[2]
                producto_id = get_producto_id_por_nombre(nombre_producto)
                if producto_id:
                    comanda_data.append({
                        "producto_id": producto_id,
                        "cantidad": cantidad
                    })

            await enviar_comanda_a_grupo(context, mesa_id, camarero, comanda_data, actualizacion=True)

            await ver_mesas(update, context)
            return

        except Exception as e:
            await update.message.reply_text(f"❌ Cantidad inválida. Detalles: {e}")
            return



    if not user_data.get("accion"):
        return
    
    if user_data["accion"] == "añadir":
        try:
            nombre, precio = update.message.text.split(",")
            agregar_producto(nombre.strip(), float(precio.strip()))
            await update.message.reply_text("Producto añadido.")
            await start(update, context)
        except:
            await update.message.reply_text("Formato incorrecto.")
    elif user_data["accion"] == "modificar":
        try:
            nombre, precio = update.message.text.split(",")
            modificar_producto(user_data["producto_id"], nombre.strip(), float(precio.strip()))
            await update.message.reply_text("Producto modificado.")
            await start(update, context)
        except:
            await update.message.reply_text("Formato incorrecto.")
            
    elif user_data["accion"] == "tomar_pedido" and "producto_seleccionado" in user_data:
        try:
            cantidad = int(update.message.text.strip())
            prod_id = user_data["producto_seleccionado"]

            if "edit_index" in user_data:
                index = user_data["edit_index"]
                user_data["comanda"][index]["cantidad"] = cantidad
                producto = obtener_producto_por_id(prod_id)
                await update.message.reply_text(f"✏️ Cantidad actualizada: {cantidad} x {producto[1]}")
                del user_data["edit_index"]
            else:
                user_data["comanda"].append({"producto_id": prod_id, "cantidad": cantidad})
                producto = obtener_producto_por_id(prod_id)
                await update.message.reply_text(f"✅ {cantidad} x {producto[1]} añadido.")

            del user_data["producto_seleccionado"]
            await mostrar_productos_para_pedido(update.message, user_data)
            return  # 👈 ESTA LÍNEA ES CLAVE PARA PARAR

        except Exception as e:
            await update.message.reply_text(f"Cantidad no válida. Detalles: {e}")

    elif "editar_comanda_id" in user_data:
        try:
            cantidad_a_eliminar = int(update.message.text.strip())
            comanda_id = user_data["editar_comanda_id"]
            comanda = obtener_comanda_por_id(comanda_id)
            cantidad_actual = comanda[2]

            if cantidad_a_eliminar >= cantidad_actual:
                borrar_comanda_por_id(comanda_id)
                await update.message.reply_text(f"🗑️ Se eliminaron todas las unidades de {comanda[1]}.")
            else:
                nueva_cantidad = cantidad_actual - cantidad_a_eliminar
                actualizar_cantidad_comanda(comanda_id, nueva_cantidad)
                await update.message.reply_text(f"✏️ Se eliminaron {cantidad_a_eliminar}. Quedan {nueva_cantidad} x {comanda[1]}.")

            del user_data["editar_comanda_id"]
            await ver_mesas(update, context)
            return

        except Exception as e:
            await update.message.reply_text(f"❌ Cantidad inválida. Detalles: {e}")


# Funciones auxiliares
# --- Función para registrar comandos sugeridos ---
async def set_comandos(app):
    comandos = [
        BotCommand("start", "Inicio"),
        BotCommand("vercarta", "Ver Carta"),
        BotCommand("tomarnota", "Tomar Nota"),
        BotCommand("vermesas", "Ver Mesas")
    ]
    await app.bot.set_my_commands(comandos)

async def mostrar_productos_para_pedido(context_entity, user_data):
    # Detectar si viene de un mensaje de texto o un botón
    if hasattr(context_entity, "message"):  # CallbackQuery
        user_id = context_entity.from_user.id
        send_message = context_entity.message.reply_text
    else:  # Message
        user_id = context_entity.from_user.id
        send_message = context_entity.reply_text

    productos = obtener_productos()
    keyboard = [[InlineKeyboardButton(f"{p[1]} ({p[2]:.2f}€)", callback_data=f"pedido_{p[0]}")] for p in productos]
    keyboard.append([
        InlineKeyboardButton("✅ Confirmar Pedido", callback_data="confirmar_pedido"),
        InlineKeyboardButton("❌ Cancelar", callback_data="cancelar_pedido")
    ])

    mensaje = "Selecciona un producto para añadir:\n\n"
    if user_data.get("comanda"):
        mensaje += "📝 *Pedido actual:*\n"
        for i, item in enumerate(user_data["comanda"]):
            producto = obtener_producto_por_id(item["producto_id"])
            mensaje += f"- {item['cantidad']} x {producto[1]} ({producto[2]:.2f}€ c/u)\n"

        edit_keyboard = [
            [InlineKeyboardButton(f"📝 Modificar {obtener_producto_por_id(item['producto_id'])[1]}", callback_data=f"mod_com_{i}"),
             InlineKeyboardButton("🗑️ Eliminar", callback_data=f"del_com_{i}")]
            for i, item in enumerate(user_data["comanda"])
        ]
        keyboard = edit_keyboard + keyboard
    else:
        mensaje += "_No has añadido nada todavía._"

    await send_message(mensaje, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))

async def tomar_nota(entity, context):
    keyboard = [[InlineKeyboardButton(f"Mesa {i}", callback_data=f"mesa_{i}")] for i in range(1, NUM_MESAS + 1)]

    if hasattr(entity, "message"):
        # Viene de botón
        await entity.message.reply_text("Selecciona la mesa:", reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        # Viene de comando
        await entity.reply_text("Selecciona la mesa:", reply_markup=InlineKeyboardMarkup(keyboard))


async def mostrar_carta(entity):
    productos = obtener_productos()
    if not productos:
        if hasattr(entity, "reply_text"):
            await entity.reply_text("La carta está vacía.")
        else:
            await entity.message.reply_text("La carta está vacía.")
        return

    mensaje = "📋 *Carta actual:*\n\n"
    for p in productos:
        mensaje += f"{p[1]} - {p[2]:.2f}€\n"

    if hasattr(entity, "reply_text"):  # viene de un comando (/vercarta)
        await entity.reply_text(mensaje, parse_mode="Markdown")
        # No mostramos botones porque no se pueden accionar desde un Message
    else:  # viene de un botón (CallbackQuery)
        await entity.message.reply_text(mensaje, parse_mode="Markdown")

        keyboard = [
            [InlineKeyboardButton("✏️ Modificar Producto", callback_data="modificar_menu")],
            [InlineKeyboardButton("➕ Añadir Producto", callback_data="añadir_producto")],
            [InlineKeyboardButton("🗑️ Borrar Producto", callback_data="borrar_menu")],
            [InlineKeyboardButton("🏠 Volver al Menú Principal", callback_data="volver_al_menu")]
        ]
        await entity.message.reply_text("¿Qué te gustaría hacer?", reply_markup=InlineKeyboardMarkup(keyboard))

async def mostrar_menu_para_modificar(query):
    productos = obtener_productos()
    keyboard = []
    for prod in productos:
        keyboard.append([InlineKeyboardButton(f"{prod[1]} ({prod[2]}€)", callback_data=f"mod_{prod[0]}")])
    keyboard.append([InlineKeyboardButton("Volver al Menú Principal", callback_data="volver_al_menu")])
    await query.message.reply_text("Selecciona el producto a modificar:", reply_markup=InlineKeyboardMarkup(keyboard))

async def ver_mesas(entity, context):
    for mesa in range(1, NUM_MESAS + 1):
        comandas = obtener_comandas_por_mesa(mesa)
        if not comandas:
            continue  # ⛔️ no mostrar mesas vacías

        mensaje = f"🪑 *Mesa {mesa}*:\n"
        total = 0
        for c in comandas:
            producto, cantidad, precio, camarero, hora = c[1], c[2], c[3], c[4], c[5]
            subtotal = cantidad * precio
            total += subtotal
            mensaje += f"- {cantidad} x {producto} ({precio:.2f}€) = {subtotal:.2f}€\n"
        mensaje += f"👤 Camarero: {camarero}\n🕒 Última: {hora}\n💶 *Total: {total:.2f}€*"

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(f"✏️ Modificar Mesa {mesa}", callback_data=f"modificar_mesa_{mesa}"),
                InlineKeyboardButton(f"✅ Cerrar Mesa {mesa}", callback_data=f"confirmar_cierre_{mesa}")
            ]
        ])

        if hasattr(entity, "message"):
            await entity.message.reply_text(mensaje, parse_mode="Markdown", reply_markup=keyboard)
        else:
            await entity.reply_text(mensaje, parse_mode="Markdown", reply_markup=keyboard)

async def mostrar_carta_con_borrar(query):
    productos = obtener_productos()
    if not productos:
        await query.message.reply_text("La carta está vacía.")
        return

    mensaje = "📋 *Carta actual:*\n\n"
    keyboard = []
    for prod in productos:
        mensaje += f"ID {prod[0]}: {prod[1]} - {prod[2]:.2f}€\n"
        keyboard.append([InlineKeyboardButton(f"Borrar {prod[1]}", callback_data=f"borrar_{prod[0]}")])

    keyboard.append([InlineKeyboardButton("Volver al Menú Principal", callback_data="volver_al_menu")])

    await query.message.reply_text(mensaje, parse_mode="Markdown")
    await query.message.reply_text("Selecciona un producto para borrar:", reply_markup=InlineKeyboardMarkup(keyboard))

async def enviar_comanda_a_grupo(context, mesa, camarero, comanda, actualizacion=False):
    hora_actual = datetime.now().strftime("%H:%M")
    encabezado = "♻️ *Comanda actualizada*" if actualizacion else "📣 *Nueva comanda enviada*"

    mensaje = f"{encabezado}\n🪑 *Mesa {mesa}*\n👤 Camarero: {camarero}\n🕒 Hora: {hora_actual}\n\n"
    total = 0

    for item in comanda:
        producto = obtener_producto_por_id(item["producto_id"])
        nombre = producto[1]
        precio = producto[2]
        cantidad = item["cantidad"]
        subtotal = cantidad * precio
        total += subtotal
        mensaje += f"- {cantidad} x {nombre} ({precio:.2f}€) = {subtotal:.2f}€\n"

    mensaje += f"\n💶 *Total: {total:.2f}€*"

    await context.bot.send_message(
        chat_id=GRUPO_COCINA_CHAT_ID,
        text=mensaje,
        parse_mode="Markdown"
    )

# --- Main del bot ---
def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("vercarta", ver_carta_cmd))
    app.add_handler(CommandHandler("tomarnota", tomar_nota_cmd))
    app.add_handler(CommandHandler("vermesas", ver_mesas_cmd))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, mensaje))

    app.post_init = set_comandos
    print("🤖 Bot corriendo...")
    app.run_polling()

if __name__ == "__main__":
    main()