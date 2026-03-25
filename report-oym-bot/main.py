import os, asyncio, logging, threading, json
from datetime import datetime
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
from meteo import get_forecast
from formatter import format_report, format_portfolio_report
from server import run_server, load_config, save_config
from gpm import get_plant_data, get_portfolio_summary

logging.basicConfig(level=logging.INFO, format="%(asctime)s — %(levelname)s — %(message)s")
logger = logging.getLogger(__name__)

TOKEN   = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
PORT    = int(os.environ.get("PORT", 8080))

def get_planta_cfg(key="san_rafael"):
    cfg = load_config()
    return cfg["plantas"].get(key, {})

async def send_report(app, planta_key="san_rafael"):
    p = get_planta_cfg(planta_key)
    if not p:
        logger.error(f"Planta {planta_key} no encontrada")
        return
    logger.info(f"Generando reporte {p['nombre']}...")
    meteo   = get_forecast(p["lat"], p["lon"])
    gpm_d   = None
    if os.environ.get("GPM_USER"):
        try:
            gpm_d = get_plant_data(planta_key)
        except Exception as e:
            logger.warning(f"GPM error: {e}")
            gpm_d = {"error": str(e)}
    msg = format_report(meteo, p, gpm_d)
    await app.bot.send_message(chat_id=CHAT_ID, text=msg, parse_mode="HTML")
    logger.info("Reporte enviado OK")

async def send_portfolio(app):
    logger.info("Generando reporte portafolio...")
    if os.environ.get("GPM_USER"):
        try:
            portfolio = get_portfolio_summary()
            msg = format_portfolio_report(portfolio)
            await app.bot.send_message(chat_id=CHAT_ID, text=msg, parse_mode="HTML")
            logger.info("Portafolio enviado OK")
            return
        except Exception as e:
            logger.warning(f"Error portafolio GPM: {e}")
    await app.bot.send_message(chat_id=CHAT_ID, text="⚠️ No se pudo obtener datos del portafolio. Configura GPM_USER y GPM_PASSWORD.", parse_mode="HTML")

async def cmd_start(update, context):
    await update.message.reply_text(
        "☀️ <b>Bot Solar — Andes Solar</b>\n\n"
        "/pronostico — Pronóstico planta por defecto (San Rafael)\n"
        "/planta [nombre] — Pronóstico de una planta específica\n"
        "/portafolio — Resumen de todas las plantas\n"
        "/plantas — Listar plantas disponibles\n"
        "/config — Ver configuración\n"
        "/setconfig — Modificar parámetros\n"
        "/csv — URLs CSV para Power BI\n"
        "/start — Este mensaje",
        parse_mode="HTML"
    )

async def cmd_pronostico(update, context):
    await update.message.reply_text("⏳ Consultando datos...")
    p     = get_planta_cfg("san_rafael")
    meteo = get_forecast(p["lat"], p["lon"])
    gpm_d = None
    if os.environ.get("GPM_USER"):
        try: gpm_d = get_plant_data("san_rafael")
        except Exception as e: gpm_d = {"error": str(e)}
    msg = format_report(meteo, p, gpm_d)
    await update.message.reply_text(msg, parse_mode="HTML")

async def cmd_planta(update, context):
    args = context.args
    if not args:
        cfg = load_config()
        lista = "\n".join(f"  • {k} — {v['nombre']}" for k,v in cfg["plantas"].items())
        await update.message.reply_text(f"Uso: /planta [clave]\n\nPlantas disponibles:\n{lista}")
        return
    key = args[0].lower().replace(" ","_")
    cfg = load_config()
    if key not in cfg["plantas"]:
        await update.message.reply_text(f"Planta '{key}' no encontrada. Usa /plantas para ver la lista.")
        return
    await update.message.reply_text("⏳ Consultando datos...")
    p     = cfg["plantas"][key]
    meteo = get_forecast(p["lat"], p["lon"])
    gpm_d = None
    if os.environ.get("GPM_USER"):
        try: gpm_d = get_plant_data(key)
        except Exception as e: gpm_d = {"error": str(e)}
    msg = format_report(meteo, p, gpm_d)
    await update.message.reply_text(msg, parse_mode="HTML")

async def cmd_portafolio(update, context):
    await update.message.reply_text("⏳ Consultando todas las plantas...")
    if os.environ.get("GPM_USER"):
        try:
            portfolio = get_portfolio_summary()
            msg = format_portfolio_report(portfolio)
            await update.message.reply_text(msg, parse_mode="HTML")
            return
        except Exception as e:
            await update.message.reply_text(f"⚠️ Error: {e}")
            return
    await update.message.reply_text("⚠️ Configura GPM_USER y GPM_PASSWORD en Railway.")

async def cmd_plantas(update, context):
    cfg = load_config()
    lineas = ""
    for k,v in cfg["plantas"].items():
        lineas += f"  • <code>{k}</code> — {v['nombre']} ({v['cap_kwp']:.0f} kWp)\n"
    await update.message.reply_text(f"🌱 <b>Plantas disponibles:</b>\n\n{lineas}\nUsa: /planta [clave]", parse_mode="HTML")

async def cmd_config(update, context):
    cfg = load_config()
    p   = cfg["plantas"]["san_rafael"]
    await update.message.reply_text(
        f"⚙️ <b>Config San Rafael</b>\n\n"
        f"  Cap instalada: <b>{p['cap_kwp']} kWp</b>\n"
        f"  PR objetivo:   <b>{p['pr_objetivo']*100:.1f}%</b>\n"
        f"  Disp objetivo: <b>{p['disp_objetivo']}%</b>\n\n"
        f"Modificar: <code>/setconfig cap_kwp 3000</code>",
        parse_mode="HTML"
    )

async def cmd_setconfig(update, context):
    args = context.args
    if len(args) != 2:
        await update.message.reply_text("Uso: /setconfig <parametro> <valor>")
        return
    key, val = args[0], args[1]
    campos = ["cap_kwp","pr_objetivo","disp_objetivo"]
    if key not in campos:
        await update.message.reply_text(f"Parámetros válidos: {', '.join(campos)}")
        return
    try:
        cfg = load_config()
        cfg["plantas"]["san_rafael"][key] = float(val)
        save_config(cfg)
        await update.message.reply_text(f"✅ <b>{key}</b> → <b>{val}</b>", parse_mode="HTML")
    except ValueError:
        await update.message.reply_text("El valor debe ser un número.")

async def cmd_csv(update, context):
    domain = os.environ.get("RAILWAY_PUBLIC_DOMAIN","")
    if domain:
        await update.message.reply_text(
            f"📊 <b>Endpoints CSV para Power BI:</b>\n\n"
            f"Horario:\n<code>https://{domain}/csv/horario</code>\n\n"
            f"Diario:\n<code>https://{domain}/csv/diario</code>\n\n"
            f"GPM resumen:\n<code>https://{domain}/api/portafolio</code>",
            parse_mode="HTML"
        )
    else:
        await update.message.reply_text("Agrega RAILWAY_PUBLIC_DOMAIN en las variables de Railway.")

async def post_init(app):
    scheduler = AsyncIOScheduler(timezone="America/Santiago")
    scheduler.add_job(send_portfolio, trigger="cron", hour=7, minute=0, args=[app], id="portfolio_diario")
    scheduler.start()
    logger.info("Scheduler iniciado — reporte portafolio 07:00 AM Santiago")

def main():
    web_thread = threading.Thread(target=run_server, args=(PORT,), daemon=True)
    web_thread.start()
    logger.info(f"Servidor web en puerto {PORT}")

    app = Application.builder().token(TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start",       cmd_start))
    app.add_handler(CommandHandler("pronostico",  cmd_pronostico))
    app.add_handler(CommandHandler("planta",      cmd_planta))
    app.add_handler(CommandHandler("portafolio",  cmd_portafolio))
    app.add_handler(CommandHandler("plantas",     cmd_plantas))
    app.add_handler(CommandHandler("config",      cmd_config))
    app.add_handler(CommandHandler("setconfig",   cmd_setconfig))
    app.add_handler(CommandHandler("csv",         cmd_csv))

    logger.info("Bot iniciado y escuchando...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
