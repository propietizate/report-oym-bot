"""
gpm.py — Módulo de consulta a GPM Plus API
Obtiene datos reales de generación para todas las plantas de Andes Solar.
"""
import os
import json
import logging
import requests
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

CONFIG_FILE = "config.json"
_token_cache = {"token": None, "expires": None}


def load_config() -> dict:
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, encoding="utf-8") as f:
            return json.load(f)
    raise FileNotFoundError(f"No se encontró {CONFIG_FILE}")


def get_token() -> str:
    """Obtiene o renueva el bearer token de GPM."""
    now = datetime.now()

    # Usar token cacheado si aún es válido (con 5 min de margen)
    if _token_cache["token"] and _token_cache["expires"]:
        if now < _token_cache["expires"] - timedelta(minutes=5):
            return _token_cache["token"]

    cfg = load_config()
    base_url = cfg.get("gpm_base_url", "https://webapiandessolar.horizon.greenpowermonitor.com")
    user     = os.environ.get("GPM_USER", "")
    password = os.environ.get("GPM_PASSWORD", "")

    if not user or not password:
        raise ValueError("Variables de entorno GPM_USER y GPM_PASSWORD no configuradas")

    logger.info("Obteniendo token GPM...")
    resp = requests.post(
        f"{base_url}/api/Account/Token",
        json={"username": user, "password": password},
        timeout=15
    )
    resp.raise_for_status()
    data  = resp.json()
    token = data["AccessToken"]

    _token_cache["token"]   = token
    _token_cache["expires"] = now + timedelta(hours=23)
    logger.info("Token GPM obtenido OK")
    return token


def fetch_datasources(ds_ids: list[int], fecha: str, token: str, base_url: str) -> dict[int, float]:
    """
    Consulta /api/DataList/v2 para una fecha dada.
    Retorna {datasource_id: value}.
    """
    if not ds_ids:
        return {}

    ids_str = ",".join(str(i) for i in ds_ids)
    try:
        resp = requests.get(
            f"{base_url}/api/DataList/v2",
            headers={"Authorization": f"Bearer {token}"},
            params={
                "dataSourceIds": ids_str,
                "startDate":     f"{fecha} 00:00:00",
                "endDate":       f"{fecha} 23:59:59",
                "grouping":      "day",
                "granularity":   1,
            },
            timeout=20
        )
        resp.raise_for_status()
        result = {}
        for row in resp.json():
            ds_id = row.get("DataSourceId")
            val   = row.get("Value")
            if ds_id and val is not None:
                result[ds_id] = round(float(val), 3)
        return result
    except Exception as e:
        logger.warning(f"Error consultando DataList/v2: {e}")
        return {}


def fetch_alerts(plant_id: int, token: str, base_url: str, fecha: str) -> list[dict]:
    """Obtiene alertas activas de una planta."""
    inicio = (datetime.strptime(fecha, "%Y-%m-%d") - timedelta(days=30)).strftime("%Y-%m-%d")
    try:
        resp = requests.get(
            f"{base_url}/api/Alert/GetAlertsByStatus",
            headers={"Authorization": f"Bearer {token}"},
            params={
                "plantIdentifier": plant_id,
                "startTime":       f"{inicio} 00:00:00",
                "endTime":         f"{fecha} 23:59:59",
                "status":          1,  # Activas
            },
            timeout=15
        )
        resp.raise_for_status()
        return resp.json() if isinstance(resp.json(), list) else []
    except Exception as e:
        logger.warning(f"Error obteniendo alertas planta {plant_id}: {e}")
        return []


def get_plant_data(planta_key: str, fecha: str | None = None) -> dict:
    """
    Obtiene todos los datos de generación de una planta para una fecha.
    fecha: 'YYYY-MM-DD' — por defecto ayer.
    """
    if fecha is None:
        fecha = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

    cfg      = load_config()
    base_url = cfg.get("gpm_base_url", "https://webapiandessolar.horizon.greenpowermonitor.com")

    if planta_key not in cfg["plantas"]:
        raise KeyError(f"Planta '{planta_key}' no encontrada en config.json")

    p  = cfg["plantas"][planta_key]
    ds = p.get("datasources", {})

    token = get_token()

    # Construir lista de IDs a consultar (máx 10 por llamada)
    ids_batch1 = []
    id_map     = {}
    for cat in ["energia", "pr", "disponibilidad", "poa", "insolacion",
                "energia_obj", "pr_obj", "disp_obj", "temp_ambiente"]:
        if cat in ds:
            ds_id = ds[cat]["id"]
            ids_batch1.append(ds_id)
            id_map[ds_id] = cat

    values = fetch_datasources(ids_batch1[:10], fecha, token, base_url)

    # Mapear valores a categorías
    resultado = {
        "planta_key":  planta_key,
        "nombre":      p["nombre"],
        "plant_id":    p["plant_id"],
        "fecha":       fecha,
        "cap_kwp":     p["cap_kwp"],
        "pr_objetivo": p.get("pr_objetivo", 77.0),
        "disp_objetivo": p.get("disp_objetivo", 99.0),
        "lat":         p["lat"],
        "lon":         p["lon"],
    }

    for ds_id, cat in id_map.items():
        resultado[cat] = values.get(ds_id)

    # Convertir energía a MWh si viene en kWh
    if resultado.get("energia") is not None:
        resultado["energia_mwh"] = round(resultado["energia"] / 1000, 3)
    else:
        resultado["energia_mwh"] = None

    if resultado.get("energia_obj") is not None:
        resultado["energia_obj_mwh"] = round(resultado["energia_obj"] / 1000, 3)
    else:
        resultado["energia_obj_mwh"] = None

    # Delta vs objetivo
    if resultado.get("pr") and resultado.get("pr_objetivo"):
        resultado["delta_pr"] = round(resultado["pr"] - resultado["pr_objetivo"], 2)
    if resultado.get("energia_mwh") and resultado.get("energia_obj_mwh"):
        resultado["delta_energia"] = round(resultado["energia_mwh"] - resultado["energia_obj_mwh"], 3)

    # Alertas activas
    alertas = fetch_alerts(p["plant_id"], token, base_url, fecha)
    resultado["alertas_activas"]  = len(alertas)
    resultado["alertas_detalle"]  = [
        {
            "id":        a.get("AlertID"),
            "nombre":    a.get("AlarmName", "—"),
            "tipo":      a.get("AlertType", "—"),
            "elemento":  a.get("ElementName", "—"),
            "activacion": a.get("ActivationTime", "—"),
        }
        for a in alertas[:5]
    ]

    logger.info(f"{p['nombre']} — {fecha}: {resultado.get('energia_mwh')} MWh, PR {resultado.get('pr')}%, Disp {resultado.get('disponibilidad')}%")
    return resultado


def get_all_plants_data(fecha: str | None = None) -> dict[str, dict]:
    """Obtiene datos de todas las plantas para una fecha."""
    if fecha is None:
        fecha = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

    cfg     = load_config()
    results = {}
    for key in cfg["plantas"]:
        try:
            results[key] = get_plant_data(key, fecha)
        except Exception as e:
            logger.error(f"Error obteniendo datos de {key}: {e}")
            results[key] = {"planta_key": key, "nombre": cfg["plantas"][key]["nombre"], "error": str(e)}
    return results


def get_portfolio_summary(fecha: str | None = None) -> dict:
    """Resumen del portafolio completo."""
    if fecha is None:
        fecha = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

    plants_data = get_all_plants_data(fecha)
    total_kwp   = sum(p.get("cap_kwp", 0) for p in plants_data.values())
    total_mwh   = sum(p.get("energia_mwh") or 0 for p in plants_data.values())
    total_alertas = sum(p.get("alertas_activas") or 0 for p in plants_data.values())

    plantas_ok   = [p for p in plants_data.values() if (p.get("disponibilidad") or 0) >= 95]
    plantas_warn = [p for p in plants_data.values() if 0 < (p.get("disponibilidad") or 0) < 95]
    plantas_off  = [p for p in plants_data.values() if (p.get("disponibilidad") or 0) == 0]

    # PR promedio ponderado por capacidad
    pr_pond = None
    total_cap_con_pr = sum(p.get("cap_kwp", 0) for p in plants_data.values() if p.get("pr"))
    if total_cap_con_pr > 0:
        pr_pond = round(
            sum(p.get("pr", 0) * p.get("cap_kwp", 0) for p in plants_data.values() if p.get("pr"))
            / total_cap_con_pr, 2
        )

    return {
        "fecha":           fecha,
        "total_kwp":       total_kwp,
        "total_mwh":       round(total_mwh, 2),
        "pr_promedio":     pr_pond,
        "total_alertas":   total_alertas,
        "plantas_ok":      len(plantas_ok),
        "plantas_warn":    len(plantas_warn),
        "plantas_off":     len(plantas_off),
        "n_plantas":       len(plants_data),
        "plantas":         plants_data,
    }
