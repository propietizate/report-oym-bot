import requests

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

def get_forecast(lat: float, lon: float) -> dict:
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "shortwave_radiation,direct_normal_irradiance,diffuse_radiation,temperature_2m,cloud_cover,precipitation_probability",
        "daily": "shortwave_radiation_sum,temperature_2m_max,temperature_2m_min,precipitation_sum,sunrise,sunset,cloud_cover_mean",
        "timezone": "America/Santiago",
        "forecast_days": 7
    }
    resp = requests.get(OPEN_METEO_URL, params=params, timeout=15)
    resp.raise_for_status()
    return resp.json()
