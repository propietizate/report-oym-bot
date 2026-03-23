# Bot Solar — San Rafael ☀️

Bot de Telegram para pronóstico meteorológico del Parque Solar San Rafael.
Envía reporte diario automático a las 07:00 AM (Santiago) y responde al comando `/pronostico`.

## Comandos

| Comando | Descripción |
|---|---|
| `/start` | Mensaje de bienvenida |
| `/pronostico` | Pronóstico solar 7 días en el momento |

## Variables de entorno

Configura estas variables en Railway (nunca en el código):

```
TELEGRAM_TOKEN=tu_token_de_botfather
TELEGRAM_CHAT_ID=-5206534477
```

## Deploy en Railway

1. Sube este repo a GitHub
2. En Railway: New Project → Deploy from GitHub repo
3. Agrega las variables de entorno en Settings → Variables
4. Railway detecta el Procfile y despliega automáticamente

## Estructura

```
main.py        — Bot principal + scheduler 07:00 AM
meteo.py       — Llamada a Open-Meteo API
formatter.py   — Formato del mensaje Telegram
requirements.txt
Procfile       — Configuración Railway
.env.example   — Variables de entorno (referencia)
```

## Datos meteorológicos

Fuente: [Open-Meteo](https://open-meteo.com/) — gratuito, sin API key.
Variables: GHI, DNI, irradiancia difusa, temperatura, nubosidad, precipitación.

## Agregar más parques

En `main.py`, agrega entradas al diccionario `PLANTAS`:

```python
PLANTAS = {
    "san_rafael": {
        "nombre": "San Rafael",
        "lat": -35.335122,
        "lon": -71.594544,
        "cap_kwp": 6000,
        "pr": 0.77,
    },
    "chepica": {
        "nombre": "Chepica I",
        "lat": -34.123,
        "lon": -71.456,
        "cap_kwp": 4500,
        "pr": 0.75,
    }
}
```
