import os
import logging
import threading
from datetime import datetime
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.error import Conflict, NetworkError, TimedOut
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters
from meteo import get_forecast
from formatter import format_report, format_portfolio_report
from server import run_server, load_config, save_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s — %(levelname)s — %(message)s")
logger = logging.getLogger(__name__)

TOKEN   = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
PORT    = int(os.environ.get("PORT", 8080))

MENU_KEYBOARD = ReplyKeyboardMarkup([
    ["☀️ San Rafael",     "🌱 Portafolio"],
    ["🌤 Pronóstico",     "🏭 Ver plantas"],
    ["⚙️ Configuración",  "📊 Links CSV"],
], resize_keyboard=True, one_time_keyboard=False)

PLANTAS_KEYBOARD = ReplyKeyboardMarkup([
    ["alicahue",      "chepica"],
    ["condor_pelvin", "la_chimba_bis"],
    ["la_ligua",      "petorca"],
    ["san_rafael",    "santa_adriana"],
    ["↩️ Volver al menú"],
], resize_keyboard=True, one_time_keyboard=True)


async def error_handler(update, context):
    err = context.error
    if isinstance(err, Conflict):
        logger.warning("409 Conflict — otra instancia activa, reconectando...")
        return
    if isinstance(err, (NetworkError, TimedOut)):
        logger.warning(f"Error de red temporal: {err}")
        return
    logger.error(f"Error inesperado: {err}")


def get_planta_cfg(key="san_rafael"):
    cfg = load_config()
    return cfg["plantas"].get(key, {})


async def get_gpm_data(planta_key):
    if not os.environ.get("GPM_USER"):
        return None
    try:
        from gpm import get_plant_data
        return get_plant_data(planta_key)
    except Exception as e:
        logger.warning(f"GPM error ({planta_key}): {e}")
        return {"error": str(e)}


async def send_portfolio_report(app):
    logger.info("Enviando reporte portafolio 07:00...")
    if os.environ.get("GPM_USER"):
        try:
            from gpm import get_portfolio_summary
            portfolio = get_portfolio_summary()
            msg = format_portfolio_report(portfolio)
            await app.bot.send_message(chat_id=CHAT_ID, text=msg, parse_mode="HTML")
            logger.info("Portafolio enviado OK")
            return
        except Exception as e:
            logger.error(f"Error portafolio: {e}")
    await app.bot.send_message(
        chat_id=CHAT_ID,
        text="⚠️ No se pudo obtener datos del portafolio. Verifica GPM_USER y GPM_PASSWORD en Railway.",
        parse_mode="HTML"
    )


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "☀️ <b>Bot Solar — Andes Solar</b>\n\n"
        "Selecciona una opción del menú:",
        parse_mode="HTML",
        reply_markup=MENU_KEYBOARD
    )


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Menú principal:",
        reply_markup=MENU_KEYBOARD
    )


async def cmd_plantas(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cfg = load_config()
    lineas = ""
    for k, v in cfg["plantas"].items():
        lineas += f"  • <code>{k}</code> — {v['nombre']} ({v['cap_kwp']:.0f} kWp)\n"
    await update.message.reply_text(
        f"🌱 <b>Plantas disponibles:</b>\n\n{lineas}\nElige una planta:",
        parse_mode="HTML",
        reply_markup=PLANTAS_KEYBOARD
    )


async def cmd_portafolio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("⏳ Consultando todas las plantas...", reply_markup=MENU_KEYBOARD)
    if os.environ.get("GPM_USER"):
        try:
            from gpm import get_portfolio_summary
            portfolio = get_portfolio_summary()
            msg = format_portfolio_report(portfolio)
            await update.message.reply_text(msg, parse_mode="HTML", reply_markup=MENU_KEYBOARD)
            return
        except Exception as e:
            await update.message.reply_text(f"⚠️ Error GPM: {e}", reply_markup=MENU_KEYBOARD)
            return
    await update.message.reply_text(
        "⚠️ Configura GPM_USER y GPM_PASSWORD en Railway para ver datos reales.",
        reply_markup=MENU_KEYBOARD
    )


async def enviar_reporte_planta(update: Update, planta_key: str):
    cfg = load_config()
    if planta_key not in cfg["plantas"]:
        await update.message.reply_text(
            f"Planta '{planta_key}' no encontrada. Usa /plantas para ver la lista.",
            reply_markup=MENU_KEYBOARD
        )
        return
    p = cfg["plantas"][planta_key]
    await update.message.reply_text(f"⏳ Consultando {p['nombre']}...", reply_markup=MENU_KEYBOARD)
    meteo  = get_forecast(p["lat"], p["lon"])
    gpm_d  = await get_gpm_data(planta_key)
    msg    = format_report(meteo, p, gpm_d)
    await update.message.reply_text(msg, parse_mode="HTML", reply_markup=MENU_KEYBOARD)


async def cmd_pronostico(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await enviar_reporte_planta(update, "san_rafael")


async def cmd_planta(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await cmd_plantas(update, context)
        return
    key = context.args[0].lower().replace(" ", "_")
    await enviar_reporte_planta(update, key)


async def cmd_config(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cfg = load_config()
    p   = cfg["plantas"]["san_rafael"]
    await update.message.reply_text(
        f"⚙️ <b>Config San Rafael</b>\n\n"
        f"  Cap instalada:   <b>{p['cap_kwp']} kWp</b>\n"
        f"  PR objetivo:     <b>{p['pr_objetivo']*100:.1f}%</b>\n"
        f"  Disp objetivo:   <b>{p['disp_objetivo']}%</b>\n\n"
        f"Modificar:\n<code>/setconfig cap_kwp 3000</code>\n"
        f"<code>/setconfig pr_objetivo 0.78</code>",
        parse_mode="HTML",
        reply_markup=MENU_KEYBOARD
    )


async def cmd_setconfig(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    if len(args) != 2:
        await update.message.reply_text(
            "Uso: /setconfig <parametro> <valor>\n\n"
            "Parámetros: cap_kwp · pr_objetivo · disp_objetivo",
            reply_markup=MENU_KEYBOARD
        )
        return
    key, val = args[0], args[1]
    campos = ["cap_kwp", "pr_objetivo", "disp_objetivo"]
    if key not in campos:
        await update.message.reply_text(
            f"Parámetros válidos: {', '.join(campos)}",
            reply_markup=MENU_KEYBOARD
        )
        return
    try:
        cfg = load_config()
        cfg["plantas"]["san_rafael"][key] = float(val)
        save_config(cfg)
        await update.message.reply_text(
            f"✅ <b>{key}</b> → <b>{val}</b>",
            parse_mode="HTML",
            reply_markup=MENU_KEYBOARD
        )
    except ValueError:
        await update.message.reply_text("El valor debe ser un número.", reply_markup=MENU_KEYBOARD)


async def cmd_csv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    domain = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "")
    if domain:
        await update.message.reply_text(
            f"📊 <b>Endpoints CSV para Power BI:</b>\n\n"
            f"Horario:\n<code>https://{domain}/csv/horario</code>\n\n"
            f"Diario:\n<code>https://{domain}/csv/diario</code>\n\n"
            f"Dashboard:\n<code>https://{domain}</code>",
            parse_mode="HTML",
            reply_markup=MENU_KEYBOARD
        )
    else:
        await update.message.reply_text(
            "Agrega RAILWAY_PUBLIC_DOMAIN en las variables de Railway.",
            reply_markup=MENU_KEYBOARD
        )


async def handle_menu_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()

    if text == "☀️ San Rafael":
        await enviar_reporte_planta(update, "san_rafael")
    elif text == "🌱 Portafolio":
        await cmd_portafolio(update, context)
    elif text == "🌤 Pronóstico":
        await cmd_plantas(update, context)
    elif text == "🏭 Ver plantas":
        await cmd_plantas(update, context)
    elif text == "⚙️ Configuración":
        await cmd_config(update, context)
    elif text == "📊 Links CSV":
        await cmd_csv(update, context)
    elif text == "↩️ Volver al menú":
        await cmd_menu(update, context)
    else:
        # Verificar si es una clave de planta
        cfg = load_config()
        key = text.lower().replace(" ", "_")
        if key in cfg["plantas"]:
            await enviar_reporte_planta(update, key)
        else:
            await update.message.reply_text(
                "No entendí ese comando. Usa el menú:",
                reply_markup=MENU_KEYBOARD
            )


async def post_init(app: Application):
    scheduler = AsyncIOScheduler(timezone="America/Santiago")
    scheduler.add_job(
        send_portfolio_report,
        trigger="cron",
        hour=7,
        minute=0,
        args=[app],
        id="reporte_diario"
    )
    scheduler.start()
    logger.info("Scheduler iniciado — reporte diario 07:00 AM Santiago")


def main():
    web_thread = threading.Thread(target=run_server, args=(PORT,), daemon=True)
    web_thread.start()
    logger.info(f"Servidor web en puerto {PORT}")

    app = (
        Application.builder()
        .token(TOKEN)
        .post_init(post_init)
        .build()
    )

    app.add_error_handler(error_handler)

    app.add_handler(CommandHandler("start",      cmd_start))
    app.add_handler(CommandHandler("menu",       cmd_menu))
    app.add_handler(CommandHandler("pronostico", cmd_pronostico))
    app.add_handler(CommandHandler("planta",     cmd_planta))
    app.add_handler(CommandHandler("plantas",    cmd_plantas))
    app.add_handler(CommandHandler("portafolio", cmd_portafolio))
    app.add_handler(CommandHandler("config",     cmd_config))
    app.add_handler(CommandHandler("setconfig",  cmd_setconfig))
    app.add_handler(CommandHandler("csv",        cmd_csv))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_menu_buttons))

    logger.info("Bot iniciado y escuchando...")
    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=True
    )


if __name__ == "__main__":
    main()
