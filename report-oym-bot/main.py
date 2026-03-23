import os
import asyncio
import logging
from datetime import datetime
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
from meteo import get_forecast
from formatter import format_report

logging.basicConfig(level=logging.INFO, format="%(asctime)s — %(levelname)s — %(message)s")
logger = logging.getLogger(__name__)

TOKEN    = os.environ["TELEGRAM_TOKEN"]
CHAT_ID  = os.environ["TELEGRAM_CHAT_ID"]

PLANTAS = {
    "san_rafael": {
        "nombre": "San Rafael",
        "lat": -35.335122,
        "lon": -71.594544,
        "cap_kwp": 6000,
        "pr": 0.77,
    }
}

async def send_report(app: Application, planta_key: str = "san_rafael"):
    planta = PLANTAS[planta_key]
    logger.info(f"Generando reporte para {planta['nombre']}...")
    data = get_forecast(planta["lat"], planta["lon"])
    mensaje = format_report(data, planta)
    await app.bot.send_message(
        chat_id=CHAT_ID,
        text=mensaje,
        parse_mode="HTML"
    )
    logger.info("Reporte enviado OK")

async def cmd_pronostico(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("⏳ Consultando pronóstico, un momento...")
    planta = PLANTAS["san_rafael"]
    data = get_forecast(planta["lat"], planta["lon"])
    mensaje = format_report(data, planta)
    await update.message.reply_text(mensaje, parse_mode="HTML")

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "☀️ <b>Bot Solar — Andes Solar</b>\n\n"
        "Comandos disponibles:\n"
        "/pronostico — Pronóstico solar de San Rafael\n"
        "/start — Mostrar este mensaje",
        parse_mode="HTML"
    )

async def post_init(app: Application):
    scheduler = AsyncIOScheduler(timezone="America/Santiago")
    scheduler.add_job(
        send_report,
        trigger="cron",
        hour=7,
        minute=0,
        args=[app],
        id="reporte_diario"
    )
    scheduler.start()
    logger.info("Scheduler iniciado — reporte diario a las 07:00 AM Santiago")

def main():
    app = (
        Application.builder()
        .token(TOKEN)
        .post_init(post_init)
        .build()
    )
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("pronostico", cmd_pronostico))
    logger.info("Bot iniciado y escuchando...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
