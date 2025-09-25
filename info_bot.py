import os
from dotenv import load_dotenv
from telegram.ext import Updater, CommandHandler

# Cargar variables de entorno
load_dotenv()
TOKEN = os.getenv("TELEGRAM_TOKEN")

if not TOKEN:
    raise ValueError("❌ No se encontró TELEGRAM_TOKEN en el archivo .env")

def start(update, context):
    update.message.reply_text(f"Hola! Tu ID es: {update.message.from_user.id}\n"
                              f"Chat ID: {update.message.chat.id}")

def main():
    updater = Updater(TOKEN, use_context=True)
    dp = updater.dispatcher

    dp.add_handler(CommandHandler("start", start))

    updater.start_polling()
    updater.idle()

if __name__ == "__main__":
    main()
