"""
mapear_plantas.py v2
Mapea automaticamente todas las plantas GPM de Andes Solar
y genera config.json listo para el bot de Telegram.
"""
import requests
import json
import getpass
from datetime import datetime, timedelta

BASE_URL = "https://webapiandessolar.horizon.greenpowermonitor.com"

TIPOS_CLAVE = {
    73: "Total",
    75: "Budgets",
    25: "Piranómetro",
    2:  "Estación meteorológica",
    28: "Sensor Temperatura",
    0:  "Contador/Medidor",
}

DS_BUSCAR = {
    "energia": [
        "total meter energy",
        "energia activa total exportada",
        "energia activa hoy",
        "exported active energy",
        "active energy",
        "energía exportada",
        "energia exportada",
        "total energy",
        "energia total",
        "energy exported",
        "kwh total",
        "total kwh",
        "energia",
    ],
    "potencia": [
        "total meter power",
        "potencia activa",
        "active power",
        "total power",
        "potencia",
    ],
    "pr": [
        "total meter pr",
        "pr total contador",
        "pr de planta",
        "pr total planta",
        "pr planta",
        "pr total",
        "performance ratio",
        "rendimiento",
        "pr",
    ],
    "disponibilidad": [
        "total inverter availability",
        "disponibilidad total inversor",
        "disponibilidad total inversores",
        "disponibilidad total strings",
        "disponibilidad planta",
        "disponibilidad total",
        "availability",
        "disponibilidad",
    ],
    "poa": [
        "irradiancia compensada en tª",
        "irradiancia compensada en t",
        "irradiancia compensada",
        "irradiancia poa",
        "poa irradiancia",
        "irradiancia inclinada",
        "irradiancia",
    ],
    "insolacion": [
        "insolación de planta estimada",
        "insolacion de planta estimada",
        "insolación estimada",
        "insolacion estimada",
        "insolación",
        "insolacion",
        "poa sum",
        "irradiation",
    ],
    "energia_obj": [
        "energía estimada planta",
        "energia estimada planta",
        "energía estimada",
        "energia estimada",
        "energy budget",
        "energia presupuesto",
        "presupuesto energia",
        "budget energy",
    ],
    "pr_obj": [
        "pr estimado planta",
        "pr estimado",
        "pr objetivo",
        "pr budget",
        "budget pr",
    ],
    "disp_obj": [
        "disponibilidad estimada planta",
        "disponibilidad estimada",
        "disponibilidad objetivo",
        "availability budget",
    ],
    "temp_ambiente": [
        "temperatura ambiente",
        "temperatura externa",
        "temperatura ext",
        "temp ambiente",
        "ambient temperature",
        "temperature external",
        "temperatura aire",
    ],
    "temp_modulo": [
        "temperatura modulo",
        "temperatura módulo",
        "module temperature",
        "temperatura panel",
        "temp modulo",
        "temperatura modulo (sensor 1)",
    ],
}


def obtener_token(user: str, password: str) -> str:
    print("  Autenticando en GPM...")
    resp = requests.post(
        f"{BASE_URL}/api/Account/Token",
        json={"username": user, "password": password},
        timeout=15
    )
    resp.raise_for_status()
    data = resp.json()
    token = data["AccessToken"]
    print(f"  Token OK — expira en: {data['ExpiresIn']}")
    return token


def gpm_get(endpoint: str, token: str):
    resp = requests.get(
        f"{BASE_URL}{endpoint}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=15
    )
    resp.raise_for_status()
    return resp.json()


def buscar_ds(datasources: list, categoria: str) -> dict | None:
    terminos = DS_BUSCAR.get(categoria, [])
    # Primero busca coincidencia exacta, luego parcial
    for exacto in [True, False]:
        for ds in datasources:
            nombre = ds.get("DataSourceName", "").lower().strip()
            for t in terminos:
                if exacto:
                    if nombre == t:
                        return {"id": ds["DataSourceId"], "nombre": ds["DataSourceName"], "unidad": ds.get("Units", "")}
                else:
                    if t in nombre:
                        return {"id": ds["DataSourceId"], "nombre": ds["DataSourceName"], "unidad": ds.get("Units", "")}
    return None


def extraer_param(parametros: list, key: str) -> str:
    for p in parametros:
        if p["Key"].lower() == key.lower():
            return p["Value"]
    return ""


def parsear_geo(geo_str: str) -> tuple:
    try:
        parts = geo_str.split("|")
        return float(parts[0]), float(parts[1])
    except Exception:
        return 0.0, 0.0


def validar_datos(token: str, ds_ids: list) -> bool:
    if not ds_ids:
        return False
    ayer   = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    hace7  = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    ids_str = ",".join(str(i) for i in ds_ids[:3])
    try:
        resp = requests.get(
            f"{BASE_URL}/api/DataList/v2",
            headers={"Authorization": f"Bearer {token}"},
            params={
                "dataSourceIds": ids_str,
                "startDate":     f"{hace7} 00:00:00",
                "endDate":       f"{ayer} 23:59:59",
                "grouping":      "day",
                "granularity":   1
            },
            timeout=15
        )
        return len(resp.json()) > 0
    except Exception:
        return False


def mapear_planta(planta: dict, token: str) -> dict:
    plant_id   = planta["Id"]
    plant_name = planta["Name"]
    params     = planta.get("Parameters", [])

    print(f"\n  [{plant_id}] {plant_name}")

    geo_str  = extraer_param(params, "Geoposición")
    lat, lon = parsear_geo(geo_str)
    cap_kwp  = float(extraer_param(params, "Potencia Pico")    or 0)
    cap_kw   = float(extraer_param(params, "Potencia Nominal") or 0)
    altitud  = extraer_param(params, "Altitud (m)")

    print(f"    Obteniendo elementos...")
    try:
        elementos = gpm_get(f"/api/Plant/{plant_id}/Element", token)
    except Exception as e:
        print(f"    ERROR: {e}")
        return {}

    elementos_clave = [e for e in elementos if e.get("Type") in TIPOS_CLAVE]
    print(f"    {len(elementos)} elementos — {len(elementos_clave)} clave")

    datasources        = {}
    elementos_encontrados = {}

    for elem in elementos_clave:
        tipo      = elem["Type"]
        tipo_name = TIPOS_CLAVE[tipo]
        elem_id   = elem["Identifier"]
        elem_name = elem["Name"]

        print(f"    [{elem_id}] {elem_name} ({tipo_name})")
        try:
            ds_list = gpm_get(f"/api/Plant/{plant_id}/Element/{elem_id}/Datasource", token)
        except Exception as e:
            print(f"      ERROR: {e}")
            continue

        elementos_encontrados[tipo_name] = {"id": elem_id, "name": elem_name}

        # Categorías a buscar por tipo de elemento
        categorias_por_tipo = {
            73: ["energia", "potencia", "pr", "disponibilidad"],        # Total
            75: ["energia_obj", "pr_obj", "disp_obj", "insolacion"],    # Budgets
            25: ["poa", "insolacion"],                                   # Piranómetro
            2:  ["temp_ambiente"],                                       # Estación meteo
            28: ["temp_modulo"],                                         # Sensor temp
            0:  ["energia", "potencia"],                                 # Medidor (fallback)
        }

        for cat in categorias_por_tipo.get(tipo, []):
            if cat not in datasources:
                found = buscar_ds(ds_list, cat)
                if found:
                    datasources[cat] = found
                    print(f"      ✓ {cat}: [{found['id']}] {found['nombre']}")

    # Si aún falta energía, buscar en TODOS los elementos restantes
    if "energia" not in datasources:
        print(f"    Buscando energía en elementos adicionales...")
        todos = [e for e in elementos if e.get("Type") not in TIPOS_CLAVE]
        for elem in todos[:10]:  # máximo 10 para no sobrecargar
            try:
                ds_list = gpm_get(f"/api/Plant/{plant_id}/Element/{elem['Identifier']}/Datasource", token)
                found = buscar_ds(ds_list, "energia")
                if found:
                    datasources["energia"] = found
                    print(f"      ✓ energia (fallback): [{found['id']}] {found['nombre']} en {elem['Name']}")
                    break
            except Exception:
                continue

    # Validar datos recientes
    ds_ids = [v["id"] for v in datasources.values() if "id" in v]
    tiene_datos = validar_datos(token, ds_ids)
    print(f"    Datos recientes: {'✓' if tiene_datos else '✗'}")

    return {
        "plant_id":       plant_id,
        "nombre":         plant_name,
        "lat":            lat,
        "lon":            lon,
        "cap_kwp":        cap_kwp,
        "cap_kw":         cap_kw,
        "altitud_m":      float(altitud) if altitud else 0,
        "pr_objetivo":    77.0,
        "disp_objetivo":  99.0,
        "tiene_datos":    tiene_datos,
        "elementos":      elementos_encontrados,
        "datasources":    datasources,
    }


def main():
    print("=" * 55)
    print("  MAPEADOR GPM v2 — Andes Solar")
    print("=" * 55)
    print()

    user     = input("Usuario GPM: ").strip()
    password = getpass.getpass("Contraseña GPM: ")
    print()

    token  = obtener_token(user, password)
    plantas = gpm_get("/api/Plant", token)
    print(f"\n  {len(plantas)} plantas encontradas")

    config = {
        "gpm_base_url": BASE_URL,
        "generado":     datetime.now().isoformat(),
        "plantas":      {}
    }

    for planta in plantas:
        key = planta["Name"].lower().replace(" ", "_")
        resultado = mapear_planta(planta, token)
        if resultado:
            config["plantas"][key] = resultado

    with open("config.json", "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    print(f"\n{'=' * 55}")
    print(f"  config.json generado — {len(config['plantas'])} plantas")
    print("=" * 55)
    print()

    # Resumen con indicadores por datasource
    cols = ["energia", "pr", "disponibilidad", "poa"]
    header = f"  {'Planta':<20} {'kWp':>7}  " + "  ".join(f"{c[:4]:>4}" for c in cols)
    print(header)
    print("  " + "-" * 55)
    for key, p in config["plantas"].items():
        ds = p.get("datasources", {})
        indicadores = "  ".join("  ✓ " if c in ds else "  ✗ " for c in cols)
        datos = "✓" if p.get("tiene_datos") else "✗"
        print(f"  {datos} {p['nombre']:<20} {p['cap_kwp']:>7.0f}  {indicadores}")

    print()
    print("  Sube config.json al repo de GitHub.")


if __name__ == "__main__":
    main()
