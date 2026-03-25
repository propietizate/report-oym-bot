"""
mapear_plantas.py
Mapea automaticamente todas las plantas GPM de Andes Solar
y genera config.json listo para el bot de Telegram.
"""
import requests
import json
import getpass
from datetime import datetime, timedelta

BASE_URL = "https://webapiandessolar.horizon.greenpowermonitor.com"

# Tipos de elemento que nos interesan
TIPOS_CLAVE = {
    73: "Total",
    75: "Budgets",
    25: "Piranómetro",
    2:  "Estación meteorológica",
    28: "Sensor Temperatura",
    0:  "Contador/Medidor",
}

# Nombres de datasource que buscamos (lowercase para comparación)
DS_BUSCAR = {
    "energia":        ["total meter energy", "energia activa total exportada", "energia activa hoy"],
    "potencia":       ["total meter power", "potencia activa"],
    "pr":             ["total meter pr", "pr"],
    "disponibilidad": ["total inverter availability", "disponibilidad"],
    "poa":            ["irradiancia compensada en tª", "irradiancia"],
    "insolacion":     ["insolación", "insolacion"],
    "energia_obj":    ["energía estimada planta", "energia estimada planta"],
    "pr_obj":         ["pr estimado planta"],
    "disp_obj":       ["disponibilidad estimada planta"],
    "temp_ambiente":  ["temperatura ambiente", "temperatura ext"],
    "temp_modulo":    ["temperatura modulo", "temperatura módulo"],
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
    print(f"  Token obtenido — expira en: {data['ExpiresIn']}")
    return token


def gpm_get(endpoint: str, token: str) -> list | dict:
    resp = requests.get(
        f"{BASE_URL}{endpoint}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=15
    )
    resp.raise_for_status()
    return resp.json()


def buscar_ds(datasources: list, categoria: str) -> dict | None:
    """Busca el primer datasource que coincida con los nombres de la categoría."""
    terminos = DS_BUSCAR.get(categoria, [])
    for ds in datasources:
        nombre = ds.get("DataSourceName", "").lower()
        for t in terminos:
            if t in nombre:
                return {
                    "id":     ds["DataSourceId"],
                    "nombre": ds["DataSourceName"],
                    "unidad": ds.get("Units", "")
                }
    return None


def extraer_param(parametros: list, key: str) -> str:
    """Extrae un valor de la lista de Parameters de la planta."""
    for p in parametros:
        if p["Key"].lower() == key.lower():
            return p["Value"]
    return ""


def parsear_geo(geo_str: str) -> tuple[float, float]:
    """Convierte '-32.829|-70.603' a (lat, lon)."""
    try:
        parts = geo_str.split("|")
        return float(parts[0]), float(parts[1])
    except Exception:
        return 0.0, 0.0


def validar_datos(token: str, ds_ids: list) -> bool:
    """Verifica que al menos un datasource tiene datos en los últimos 7 días."""
    if not ds_ids:
        return False
    ayer = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    hace7 = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    ids_str = ",".join(str(i) for i in ds_ids[:3])
    try:
        resp = requests.get(
            f"{BASE_URL}/api/DataList/v2",
            headers={"Authorization": f"Bearer {token}"},
            params={
                "dataSourceIds": ids_str,
                "startDate": f"{hace7} 00:00:00",
                "endDate":   f"{ayer} 23:59:59",
                "grouping":  "day",
                "granularity": 1
            },
            timeout=15
        )
        data = resp.json()
        return len(data) > 0
    except Exception:
        return False


def mapear_planta(planta: dict, token: str) -> dict:
    plant_id   = planta["Id"]
    plant_name = planta["Name"]
    params     = planta.get("Parameters", [])

    print(f"\n  [{plant_id}] {plant_name}")

    # Coordenadas y parámetros desde la respuesta de /api/Plant
    geo_str = extraer_param(params, "Geoposición")
    lat, lon = parsear_geo(geo_str)
    cap_kwp  = float(extraer_param(params, "Potencia Pico") or 0)
    cap_kw   = float(extraer_param(params, "Potencia Nominal") or 0)
    altitud  = extraer_param(params, "Altitud (m)")

    # Obtener todos los elementos de la planta
    print(f"    Obteniendo elementos...")
    try:
        elementos = gpm_get(f"/api/Plant/{plant_id}/Element", token)
    except Exception as e:
        print(f"    ERROR obteniendo elementos: {e}")
        return {}

    # Filtrar elementos clave por tipo
    elementos_clave = [e for e in elementos if e.get("Type") in TIPOS_CLAVE]
    print(f"    {len(elementos)} elementos totales, {len(elementos_clave)} elementos clave")

    # Mapa de datasources por categoría
    datasources = {}
    elementos_encontrados = {}

    for elem in elementos_clave:
        tipo      = elem["Type"]
        tipo_name = TIPOS_CLAVE[tipo]
        elem_id   = elem["Identifier"]
        elem_name = elem["Name"]

        print(f"    Consultando datasources de [{elem_id}] {elem_name} ({tipo_name})...")
        try:
            ds_list = gpm_get(
                f"/api/Plant/{plant_id}/Element/{elem_id}/Datasource",
                token
            )
        except Exception as e:
            print(f"      ERROR: {e}")
            continue

        # Guardar referencia del elemento
        elementos_encontrados[tipo_name] = {
            "id":   elem_id,
            "name": elem_name
        }

        # Buscar datasources relevantes según el tipo de elemento
        if tipo == 73:  # Total
            for cat in ["energia", "potencia", "pr", "disponibilidad"]:
                if cat not in datasources:
                    found = buscar_ds(ds_list, cat)
                    if found:
                        datasources[cat] = found
                        print(f"      ✓ {cat}: [{found['id']}] {found['nombre']}")

        elif tipo == 75:  # Budgets
            for cat in ["energia_obj", "pr_obj", "disp_obj", "insolacion"]:
                if cat not in datasources:
                    found = buscar_ds(ds_list, cat)
                    if found:
                        datasources[cat] = found
                        print(f"      ✓ {cat}: [{found['id']}] {found['nombre']}")

        elif tipo == 25:  # Piranómetro — solo el primero que tenga POA
            if "poa" not in datasources:
                found = buscar_ds(ds_list, "poa")
                if found:
                    datasources["poa"] = found
                    print(f"      ✓ poa: [{found['id']}] {found['nombre']}")
            if "insolacion" not in datasources:
                found = buscar_ds(ds_list, "insolacion")
                if found:
                    datasources["insolacion"] = found
                    print(f"      ✓ insolacion: [{found['id']}] {found['nombre']}")

        elif tipo == 2:  # Estación meteorológica
            if "temp_ambiente" not in datasources:
                found = buscar_ds(ds_list, "temp_ambiente")
                if found:
                    datasources["temp_ambiente"] = found
                    print(f"      ✓ temp_ambiente: [{found['id']}] {found['nombre']}")

        elif tipo == 28:  # Sensor temperatura
            if "temp_modulo" not in datasources:
                found = buscar_ds(ds_list, "temp_modulo")
                if found:
                    datasources["temp_modulo"] = found
                    print(f"      ✓ temp_modulo: [{found['id']}] {found['nombre']}")

    # Validar que hay datos recientes
    ds_ids_validar = [v["id"] for v in datasources.values() if "id" in v]
    tiene_datos = validar_datos(token, ds_ids_validar)
    print(f"    Datos recientes disponibles: {'✓ SÍ' if tiene_datos else '✗ NO'}")

    return {
        "plant_id":    plant_id,
        "nombre":      plant_name,
        "lat":         lat,
        "lon":         lon,
        "cap_kwp":     cap_kwp,
        "cap_kw":      cap_kw,
        "altitud_m":   float(altitud) if altitud else 0,
        "pr_objetivo": 77.0,       # ajustar por planta si es necesario
        "disp_objetivo": 99.0,
        "tiene_datos": tiene_datos,
        "elementos":   elementos_encontrados,
        "datasources": datasources,
    }


def main():
    print("=" * 55)
    print("  MAPEADOR GPM — Andes Solar")
    print("=" * 55)
    print()

    user     = input("Usuario GPM: ").strip()
    password = getpass.getpass("Contraseña GPM: ")

    print()
    token = obtener_token(user, password)

    print("\nObteniendo lista de plantas...")
    plantas = gpm_get("/api/Plant", token)
    print(f"  {len(plantas)} plantas encontradas\n")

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

    # Guardar config.json
    output_file = "config.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    print(f"\n{'=' * 55}")
    print(f"  config.json generado con {len(config['plantas'])} plantas")
    print(f"  Archivo: {output_file}")
    print("=" * 55)

    # Resumen
    print("\nRESUMEN:\n")
    for key, p in config["plantas"].items():
        ds_count = len(p.get("datasources", {}))
        datos    = "✓" if p.get("tiene_datos") else "✗"
        print(f"  {datos} [{p['plant_id']}] {p['nombre']:<20} "
              f"{p['cap_kwp']:>7.0f} kWp  "
              f"{ds_count} datasources mapeados")

    print("\nListo. Sube config.json al repo de GitHub.")


if __name__ == "__main__":
    main()
