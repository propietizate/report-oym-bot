"""
formatter.py — Formatea mensajes Telegram combinando GPM + Open-Meteo
"""
from datetime import datetime

DIAS_ES  = ["Lunes","Martes","Miércoles","Jueves","Viernes","Sábado","Domingo"]
MESES_ES = ["","Ene","Feb","Mar","Abr","May","Jun","Jul","Ago","Sep","Oct","Nov","Dic"]
TIPOS_ALERTA = {
    "Communication":"Comunicación","Production":"Producción","Stop":"Parada",
    "Warning":"Advertencia","Scheduled":"Programada","Preventive":"Preventiva","Finding":"Hallazgo",
}

def fmt(v, dec=1):
    if v is None: return "—"
    return f"{v:,.{dec}f}".replace(",","X").replace(".",",").replace("X",".")

def fmtpct(v):
    if v is None: return "—"
    return f"{v:.1f}%"

def dicon(val):
    if val is None: return ""
    return "▲" if val >= 0 else "▼"

def condicion(cloud, precip):
    if precip and precip > 0.5: return "🌧 Lluvia"
    if cloud and cloud > 70:    return "☁️ Nublado"
    if cloud and cloud > 30:    return "⛅ Parcial"
    return "☀️ Despejado"

def mj_kwh(mj):
    return round(mj/3.6,1) if mj else 0.0

def format_report(meteo_data, planta, gpm_data=None):
    daily  = meteo_data["daily"]
    now    = datetime.now()
    nombre = planta.get("nombre","Planta")

    # Bloque GPM
    bloque_gpm = ""
    if gpm_data and not gpm_data.get("error"):
        fecha_ayer = gpm_data.get("fecha","—")
        energia    = gpm_data.get("energia_mwh")
        pr_real    = gpm_data.get("pr")
        disp       = gpm_data.get("disponibilidad")
        pr_obj     = gpm_data.get("pr_objetivo",77.0)
        poa_real   = gpm_data.get("insolacion")
        alertas_n  = gpm_data.get("alertas_activas",0)
        delta_pr   = gpm_data.get("delta_pr")
        e_obj      = gpm_data.get("energia_obj_mwh")
        delta_e    = gpm_data.get("delta_energia")

        pr_icon   = "✅" if (pr_real or 0) >= pr_obj else "⚠️"
        disp_icon = "✅" if (disp or 0) >= 99 else ("⚠️" if (disp or 0) >= 95 else "🔴")
        alr_icon  = "🔴" if alertas_n > 0 else "✅"

        bloque_gpm = (
            f"⚡ <b>GENERACIÓN AYER ({fecha_ayer})</b>\n"
            f"  Energía:       <b>{fmt(energia,2)} MWh</b>"
            +(f"  (obj {fmt(e_obj,2)}  {dicon(delta_e)}{fmt(abs(delta_e) if delta_e else None,2)})" if e_obj else "")
            +f"\n  PR real:       {pr_icon} <b>{fmtpct(pr_real)}</b>"
            +(f"  ({dicon(delta_pr)}{fmt(abs(delta_pr) if delta_pr else None,1)}pp vs {fmtpct(pr_obj)})" if delta_pr is not None else "")
            +f"\n  Disponibilidad:{disp_icon} <b>{fmtpct(disp)}</b>"
            +(f"\n  POA real:      {fmt(poa_real,2)} kWh/m²" if poa_real else "")
            +f"\n  {alr_icon} Alertas:       <b>{alertas_n}</b>\n"
        )
        if alertas_n > 0 and gpm_data.get("alertas_detalle"):
            bloque_gpm += "\n  <b>Alertas:</b>\n"
            for a in gpm_data["alertas_detalle"][:3]:
                tipo = TIPOS_ALERTA.get(a.get("tipo",""),a.get("tipo","—"))
                bloque_gpm += f"  • [{tipo}] {a.get('nombre','—')}\n    {a.get('elemento','—')}\n"
        bloque_gpm += "\n"
    elif gpm_data and gpm_data.get("error"):
        bloque_gpm = f"⚡ <b>GENERACIÓN</b> — ⚠️ Sin datos: {gpm_data['error']}\n\n"

    # Bloque meteo hoy
    ghi_hoy  = mj_kwh(daily["shortwave_radiation_sum"][0])
    tmax_hoy = round(daily["temperature_2m_max"][0],1)
    tmin_hoy = round(daily["temperature_2m_min"][0],1)
    nub_hoy  = round(daily["cloud_cover_mean"][0])
    prec_hoy = daily["precipitation_sum"][0] or 0
    sun_hoy  = daily["sunrise"][0][11:16]
    set_hoy  = daily["sunset"][0][11:16]

    bloque_hoy = (
        f"🌤 <b>PRONÓSTICO HOY</b>\n"
        f"  GHI:        <b>{fmt(ghi_hoy,1)} kWh/m²</b>\n"
        f"  T° max/min: {tmax_hoy} / {tmin_hoy} °C\n"
        f"  Condición:  {condicion(nub_hoy,prec_hoy)}  —  Nubosidad: {nub_hoy}%\n"
        f"  Sol:        {sun_hoy} → {set_hoy}\n\n"
    )

    # Tabla 7 días
    tabla = ""
    ghis  = []
    for i in range(7):
        fd    = datetime.strptime(daily["time"][i],"%Y-%m-%d")
        label = f"{fd.day:02d}/{fd.month:02d}"
        ghi_d = mj_kwh(daily["shortwave_radiation_sum"][i])
        ghis.append(ghi_d)
        tmax_d = round(daily["temperature_2m_max"][i],1)
        cond_d = condicion(daily["cloud_cover_mean"][i], daily["precipitation_sum"][i] or 0)
        tabla += f"  {label}  {cond_d:<14} <b>{fmt(ghi_d,1)}</b> kWh/m²  {tmax_d}°C\n"

    # Alerta GHI bajo
    prom = sum(ghis)/len(ghis) if ghis else 0
    bajos = []
    for i,g in enumerate(ghis):
        if g < prom*0.75:
            fd = datetime.strptime(daily["time"][i],"%Y-%m-%d")
            bajos.append(f"{DIAS_ES[fd.weekday()]} ({g:.1f})")
    alerta_ghi = f"\n⚠️ <b>Baja irradiancia:</b> {', '.join(bajos)}\n" if bajos else ""

    dia_str   = f"{DIAS_ES[now.weekday()]}, {now.day} {MESES_ES[now.month]} {now.year}"
    hora_str  = now.strftime("%H:%M")

    return (
        f"☀️ <b>{nombre}</b>\n"
        f"📅 {dia_str}\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{bloque_gpm}"
        f"{bloque_hoy}"
        f"📆 <b>PRÓXIMOS 7 DÍAS</b>\n"
        f"{tabla}"
        f"{alerta_ghi}"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"📍 {planta.get('lat',0):.3f}, {planta.get('lon',0):.3f}  |  {planta.get('cap_kwp',0):.0f} kWp\n"
        f"🕐 {hora_str} hrs  ·  GPM Plus + Open-Meteo"
    )

def format_portfolio_report(portfolio, meteo_por_planta=None):
    now      = datetime.now()
    dia_str  = f"{DIAS_ES[now.weekday()]}, {now.day} {MESES_ES[now.month]} {now.year}"
    total_mwh   = portfolio.get("total_mwh",0)
    total_kwp   = portfolio.get("total_kwp",0)
    pr_prom     = portfolio.get("pr_promedio")
    alertas     = portfolio.get("total_alertas",0)
    n_ok        = portfolio.get("plantas_ok",0)
    n_total     = portfolio.get("n_plantas",0)
    alr_icon    = "🔴" if alertas>0 else "✅"

    lineas = ""
    for key,p in portfolio.get("plantas",{}).items():
        if p.get("error"):
            lineas += f"  ⚠️ {p['nombre']}: sin datos\n"
            continue
        disp = p.get("disponibilidad")
        icon = "✅" if (disp or 0)>=99 else ("⚠️" if (disp or 0)>=95 else "🔴")
        lineas += (
            f"  {icon} <b>{p['nombre']}</b>\n"
            f"     {fmt(p.get('energia_mwh'),2)} MWh  ·  PR {fmtpct(p.get('pr'))}  ·  Disp {fmtpct(disp)}\n"
        )

    return (
        f"☀️ <b>PORTAFOLIO ANDES SOLAR</b>\n"
        f"📅 {dia_str} — datos de ayer\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"⚡ <b>RESUMEN</b>\n"
        f"  Energía total:   <b>{fmt(total_mwh,1)} MWh</b>\n"
        f"  PR promedio:     <b>{fmtpct(pr_prom)}</b>\n"
        f"  {alr_icon} Alertas activas: <b>{alertas}</b>\n"
        f"  Plantas OK:      {n_ok}/{n_total}\n"
        f"  Capacidad total: {total_kwp:,.0f} kWp\n\n"
        f"📊 <b>POR PLANTA</b>\n"
        f"{lineas}"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"🕐 {now.strftime('%H:%M')} hrs  ·  GPM Plus API"
    )
