"""
formatter.py — Mensajes Telegram: datos reales GPM + pronóstico Open-Meteo
Sin estimaciones de generación. Solo datos meteorológicos reales y KPIs GPM.
"""
from datetime import datetime

DIAS_ES  = ["Lunes","Martes","Miércoles","Jueves","Viernes","Sábado","Domingo"]
MESES_ES = ["","Ene","Feb","Mar","Abr","May","Jun","Jul","Ago","Sep","Oct","Nov","Dic"]
TIPOS_ALERTA = {
    "Communication": "Comunicación",
    "Production":    "Producción",
    "Stop":          "Parada",
    "Warning":       "Advertencia",
    "Scheduled":     "Programada",
    "Preventive":    "Preventiva",
    "Finding":       "Hallazgo",
}


def fmt(v, dec=1):
    if v is None:
        return "—"
    return f"{v:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def fmtpct(v):
    if v is None:
        return "—"
    return f"{v:.1f}%"


def dicon(val):
    if val is None:
        return ""
    return "▲" if val >= 0 else "▼"


def condicion(cloud, precip):
    if precip and precip > 0.5:
        return "🌧 Lluvia"
    if cloud and cloud > 70:
        return "☁️ Nublado"
    if cloud and cloud > 30:
        return "⛅ Parcial"
    return "☀️ Despejado"


def mj_kwh(mj):
    return round(mj / 3.6, 1) if mj else 0.0


def format_report(meteo_data, planta, gpm_data=None):
    """
    Reporte por planta:
    - Bloque GPM: datos reales de generación del día anterior
    - Bloque meteo hoy: GHI, temperaturas, condición
    - Tabla 7 días: fecha, condición, GHI, T° max/min (sin estimaciones)
    """
    daily  = meteo_data["daily"]
    hourly = meteo_data["hourly"]
    now    = datetime.now()
    nombre = planta.get("nombre", "Planta")
    dia_str  = f"{DIAS_ES[now.weekday()]}, {now.day} {MESES_ES[now.month]} {now.year}"
    hora_str = now.strftime("%H:%M")

    # ── BLOQUE GPM ────────────────────────────────────────────────
    bloque_gpm = ""
    if gpm_data and not gpm_data.get("error"):
        fecha_ayer = gpm_data.get("fecha", "—")
        energia    = gpm_data.get("energia_mwh")
        pr_real    = gpm_data.get("pr")
        disp       = gpm_data.get("disponibilidad")
        pr_obj     = gpm_data.get("pr_objetivo", 77.0)
        poa_real   = gpm_data.get("insolacion")
        alertas_n  = gpm_data.get("alertas_activas", 0)
        delta_pr   = gpm_data.get("delta_pr")
        e_obj      = gpm_data.get("energia_obj_mwh")
        delta_e    = gpm_data.get("delta_energia")

        pr_icon   = "✅" if (pr_real or 0) >= pr_obj else "⚠️"
        disp_icon = "✅" if (disp or 0) >= 99 else ("⚠️" if (disp or 0) >= 95 else "🔴")
        alr_icon  = "🔴" if alertas_n > 0 else "✅"

        bloque_gpm = f"⚡ <b>GENERACIÓN AYER ({fecha_ayer})</b>\n"
        bloque_gpm += f"  Energía exportada:  <b>{fmt(energia, 2)} MWh</b>"
        if e_obj:
            bloque_gpm += f"  (obj {fmt(e_obj, 2)}  {dicon(delta_e)}{fmt(abs(delta_e) if delta_e else None, 2)})"
        bloque_gpm += f"\n  PR real:            {pr_icon} <b>{fmtpct(pr_real)}</b>"
        if delta_pr is not None:
            bloque_gpm += f"  ({dicon(delta_pr)}{fmt(abs(delta_pr), 1)}pp vs obj {fmtpct(pr_obj)})"
        bloque_gpm += f"\n  Disponibilidad:     {disp_icon} <b>{fmtpct(disp)}</b>"
        if poa_real:
            bloque_gpm += f"\n  POA real:           {fmt(poa_real, 2)} kWh/m²"
        bloque_gpm += f"\n  {alr_icon} Alertas activas:   <b>{alertas_n}</b>\n"

        if alertas_n > 0 and gpm_data.get("alertas_detalle"):
            bloque_gpm += "\n  <b>Alertas:</b>\n"
            for a in gpm_data["alertas_detalle"][:3]:
                tipo = TIPOS_ALERTA.get(a.get("tipo", ""), a.get("tipo", "—"))
                bloque_gpm += f"  • [{tipo}] {a.get('nombre', '—')}\n"
                bloque_gpm += f"    {a.get('elemento', '—')}\n"

        bloque_gpm += "\n"

    elif gpm_data and gpm_data.get("error"):
        bloque_gpm = f"⚡ <b>GENERACIÓN</b> — ⚠️ Sin datos GPM\n\n"

    # ── BLOQUE METEO HOY ──────────────────────────────────────────
    ghi_hoy  = mj_kwh(daily["shortwave_radiation_sum"][0])
    tmax_hoy = round(daily["temperature_2m_max"][0], 1)
    tmin_hoy = round(daily["temperature_2m_min"][0], 1)
    nub_hoy  = round(daily["cloud_cover_mean"][0])
    prec_hoy = daily["precipitation_sum"][0] or 0
    sun_hoy  = daily["sunrise"][0][11:16]
    set_hoy  = daily["sunset"][0][11:16]

    # Temperatura máxima y mínima horaria (horas de sol)
    today = daily["time"][0]
    temps_sol = [
        hourly["temperature_2m"][i]
        for i, t in enumerate(hourly["time"])
        if t.startswith(today) and (hourly["shortwave_radiation"][i] or 0) > 50
    ]
    tmax_sol = round(max(temps_sol), 1) if temps_sol else tmax_hoy
    tmin_sol = round(min(temps_sol), 1) if temps_sol else tmin_hoy

    bloque_hoy = (
        f"🌤 <b>CONDICIONES HOY</b>\n"
        f"  GHI:              <b>{fmt(ghi_hoy, 1)} kWh/m²</b>\n"
        f"  T° máx/mín solar: <b>{tmax_sol} / {tmin_sol} °C</b>\n"
        f"  Condición:        {condicion(nub_hoy, prec_hoy)}\n"
        f"  Nubosidad:        {nub_hoy}%\n"
        f"  Horas de sol:     {sun_hoy} → {set_hoy}\n\n"
    )

    # ── TABLA 7 DÍAS ──────────────────────────────────────────────
    tabla = ""
    ghis  = []
    for i in range(7):
        fd     = datetime.strptime(daily["time"][i], "%Y-%m-%d")
        label  = f"{DIAS_ES[fd.weekday()][:3]} {fd.day:02d}/{fd.month:02d}"
        ghi_d  = mj_kwh(daily["shortwave_radiation_sum"][i])
        ghis.append(ghi_d)
        tmax_d = round(daily["temperature_2m_max"][i], 1)
        tmin_d = round(daily["temperature_2m_min"][i], 1)
        cond_d = condicion(daily["cloud_cover_mean"][i], daily["precipitation_sum"][i] or 0)
        nub_d  = daily["cloud_cover_mean"][i] or 0
        tabla += f"  {label}  {cond_d:<13} {fmt(ghi_d, 1)} kWh/m²  {tmax_d}/{tmin_d}°C\n"

    # Alerta GHI bajo
    prom  = sum(ghis) / len(ghis) if ghis else 0
    bajos = []
    for i, g in enumerate(ghis):
        if g < prom * 0.75:
            fd = datetime.strptime(daily["time"][i], "%Y-%m-%d")
            bajos.append(f"{DIAS_ES[fd.weekday()]} ({g:.1f})")
    alerta_ghi = f"\n⚠️ <b>Baja irradiancia:</b> {', '.join(bajos)}\n" if bajos else ""

    return (
        f"☀️ <b>{nombre}</b>\n"
        f"📅 {dia_str}\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{bloque_gpm}"
        f"{bloque_hoy}"
        f"📆 <b>PRONÓSTICO 7 DÍAS</b>\n"
        f"  {'Día':<12} {'Cond':<13} {'GHI':>10}  {'T°max/min':>10}\n"
        f"  {'─'*52}\n"
        f"{tabla}"
        f"{alerta_ghi}"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"📍 {planta.get('lat', 0):.3f}, {planta.get('lon', 0):.3f}  |  {planta.get('cap_kwp', 0):.0f} kWp\n"
        f"🕐 {hora_str}  ·  GPM Plus + Open-Meteo"
    )


def format_portfolio_report(portfolio, meteo_por_planta=None):
    """Reporte resumen del portafolio completo."""
    now      = datetime.now()
    dia_str  = f"{DIAS_ES[now.weekday()]}, {now.day} {MESES_ES[now.month]} {now.year}"
    total_mwh  = portfolio.get("total_mwh", 0)
    total_kwp  = portfolio.get("total_kwp", 0)
    pr_prom    = portfolio.get("pr_promedio")
    alertas    = portfolio.get("total_alertas", 0)
    n_ok       = portfolio.get("plantas_ok", 0)
    n_warn     = portfolio.get("plantas_warn", 0)
    n_off      = portfolio.get("plantas_off", 0)
    n_total    = portfolio.get("n_plantas", 0)
    alr_icon   = "🔴" if alertas > 0 else "✅"

    lineas = ""
    for key, p in portfolio.get("plantas", {}).items():
        if p.get("error"):
            lineas += f"  ⚠️ {p['nombre']}: sin datos\n"
            continue
        disp = p.get("disponibilidad")
        icon = "✅" if (disp or 0) >= 99 else ("⚠️" if (disp or 0) >= 95 else "🔴")
        alr  = f"  🔴 {p.get('alertas_activas')} alertas" if (p.get("alertas_activas") or 0) > 0 else ""
        lineas += (
            f"  {icon} <b>{p['nombre']}</b>\n"
            f"     E: {fmt(p.get('energia_mwh'), 2)} MWh  ·  PR: {fmtpct(p.get('pr'))}  ·  Disp: {fmtpct(disp)}{alr}\n"
        )

    return (
        f"☀️ <b>PORTAFOLIO ANDES SOLAR</b>\n"
        f"📅 {dia_str} — datos de ayer\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"⚡ <b>RESUMEN</b>\n"
        f"  Energía total:    <b>{fmt(total_mwh, 1)} MWh</b>\n"
        f"  PR promedio:      <b>{fmtpct(pr_prom)}</b>\n"
        f"  {alr_icon} Alertas activas:  <b>{alertas}</b>\n"
        f"  Plantas OK:       {n_ok}/{n_total}\n"
        f"  Capacidad total:  {total_kwp:,.0f} kWp\n\n"
        f"📊 <b>POR PLANTA</b>\n"
        f"{lineas}"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"🕐 {now.strftime('%H:%M')} hrs  ·  GPM Plus API"
    )
