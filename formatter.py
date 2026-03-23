from datetime import datetime

DIAS_ES = ["Lunes","Martes","Miércoles","Jueves","Viernes","Sábado","Domingo"]
MESES_ES = ["","Ene","Feb","Mar","Abr","May","Jun","Jul","Ago","Sep","Oct","Nov","Dic"]

def mj_to_kwh(mj: float) -> float:
    return round(mj / 3.6, 1) if mj else 0.0

def condicion(cloud: float, precip: float) -> str:
    if precip and precip > 0.5:
        return "🌧 Lluvia"
    if cloud and cloud > 70:
        return "☁️ Nublado"
    if cloud and cloud > 30:
        return "⛅ Parcial"
    return "☀️ Despejado"

def alerta_irradiancia(ghis: list[float]) -> str | None:
    validos = [g for g in ghis if g > 0]
    if not validos:
        return None
    promedio = sum(validos) / len(validos)
    alertas = []
    dias_semana = ["Lunes","Martes","Miércoles","Jueves","Viernes","Sábado","Domingo"]
    for i, g in enumerate(ghis):
        if g < promedio * 0.75:
            diff = round((g - promedio) / promedio * 100)
            alertas.append(f"{dias_semana[i]} ({diff}% vs promedio)")
    return ", ".join(alertas) if alertas else None

def format_report(data: dict, planta: dict) -> str:
    daily  = data["daily"]
    hourly = data["hourly"]
    cap    = planta["cap_kwp"]
    pr     = planta["pr"]
    nombre = planta["nombre"]

    now = datetime.now()
    dia_semana = DIAS_ES[now.weekday()]
    fecha_str  = f"{now.day} {MESES_ES[now.month]} {now.year}"

    # Día 0 = hoy
    ghi_hoy  = mj_to_kwh(daily["shortwave_radiation_sum"][0])
    tmax_hoy = round(daily["temperature_2m_max"][0], 1)
    tmin_hoy = round(daily["temperature_2m_min"][0], 1)
    nub_hoy  = round(daily["cloud_cover_mean"][0])
    prec_hoy = daily["precipitation_sum"][0] or 0
    cond_hoy = condicion(nub_hoy, prec_hoy)
    gen_hoy  = round(ghi_hoy * cap * pr / 1000, 1)

    sun_hoy  = daily["sunrise"][0][11:16]
    set_hoy  = daily["sunset"][0][11:16]

    # Tabla 7 días
    tabla_dias = ""
    ghis_kwh = []
    for i in range(7):
        fecha_d = datetime.strptime(daily["time"][i], "%Y-%m-%d")
        label   = f"{fecha_d.day} {MESES_ES[fecha_d.month]}"
        ghi_d   = mj_to_kwh(daily["shortwave_radiation_sum"][i])
        ghis_kwh.append(ghi_d)
        gen_d   = round(ghi_d * cap * pr / 1000, 1)
        tmax_d  = round(daily["temperature_2m_max"][i], 1)
        cond_d  = condicion(daily["cloud_cover_mean"][i], daily["precipitation_sum"][i] or 0)
        barra   = "█" * int(ghi_d / 1) + "░" * max(0, 8 - int(ghi_d / 1))
        tabla_dias += f"  {label:<7} {cond_d:<14} {ghi_d:>4.1f} kWh/m²  →  <b>{gen_d} MWh</b>\n"

    total_semana = round(sum(ghis_kwh[i] * cap * pr / 1000 for i in range(7)), 1)

    # Alertas
    alerta = alerta_irradiancia(ghis_kwh)
    alerta_bloque = ""
    if alerta:
        alerta_bloque = f"\n⚠️ <b>Baja irradiancia:</b> {alerta}\n"

    # Hora de envío
    hora_envio = now.strftime("%H:%M")

    mensaje = (
        f"☀️ <b>Parque Solar {nombre}</b>\n"
        f"📅 {dia_semana}, {fecha_str}\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"📊 <b>HOY</b>\n"
        f"  GHI: <b>{ghi_hoy} kWh/m²</b>\n"
        f"  T° max/min: {tmax_hoy} / {tmin_hoy} °C\n"
        f"  Condición: {cond_hoy}  —  Nubosidad: {nub_hoy}%\n"
        f"  Salida sol: {sun_hoy}  |  Puesta: {set_hoy}\n"
        f"  ⚡ Generación estimada: <b>{gen_hoy} MWh</b>\n\n"
        f"📆 <b>PRÓXIMOS 7 DÍAS</b>\n"
        f"{tabla_dias}"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"⚡ <b>Total semana estimado: {total_semana} MWh</b>\n"
        f"{alerta_bloque}"
        f"\n📍 Lat: {planta['lat']} | Lon: {planta['lon']}\n"
        f"🕐 Enviado: {hora_envio} hrs  |  Fuente: Open-Meteo"
    )
    return mensaje
