# Bot Solar — Andes Solar ☀️

Bot de Telegram + Dashboard Web para monitoreo de 8 plantas solares.
Conecta GPM Plus API (datos reales) + Open-Meteo (pronóstico meteorológico).

## Comandos Telegram

| Comando | Descripción |
|---|---|
| `/start` | Lista de comandos |
| `/pronostico` | Reporte San Rafael (planta por defecto) |
| `/planta [clave]` | Reporte de cualquier planta |
| `/portafolio` | Resumen de las 8 plantas |
| `/plantas` | Listar plantas disponibles |
| `/config` | Ver configuración |
| `/setconfig <param> <valor>` | Modificar parámetros |
| `/csv` | URLs CSV para Power BI |

## Dashboard Web

Accede en `https://tu-proyecto.railway.app`

Vistas: Portafolio · Planta · Meteorología · Exportar CSV

## Variables de entorno (Railway)

```
TELEGRAM_TOKEN          = tu_token_botfather
TELEGRAM_CHAT_ID        = -5206534477
GPM_USER                = gcalderon
GPM_PASSWORD            = tu_password_gpm
PORT                    = 8080
RAILWAY_PUBLIC_DOMAIN   = tu-proyecto.railway.app
```

## Endpoints API

| URL | Descripción |
|---|---|
| `/` | Dashboard web |
| `/api/portafolio` | JSON resumen portafolio |
| `/api/meteo/{planta}` | JSON pronóstico planta |
| `/api/plantas` | JSON lista de plantas |
| `/csv/horario` | CSV horario Power BI |
| `/csv/diario` | CSV diario Power BI |
| `/health` | Estado del servicio |

## Plantas configuradas

| Clave | Nombre | kWp |
|---|---|---|
| alicahue | Alicahue | 3.363 |
| chepica | Chepica | 6.000 |
| condor_pelvin | Condor Pelvin | 3.000 |
| la_chimba_bis | La Chimba Bis | 3.000 |
| la_ligua | La Ligua | 7.514 |
| petorca | Petorca | 3.000 |
| san_rafael | San Rafael | 2.986 |
| santa_adriana | Santa Adriana | 2.986 |
