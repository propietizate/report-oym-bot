import os, csv, io, json
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from meteo import get_forecast

CONFIG_FILE = "config.json"

DEFAULT_CONFIG = {
    "gpm_base_url": "https://webapiandessolar.horizon.greenpowermonitor.com",
    "plantas": {
        "san_rafael": {
            "plant_id": 8, "nombre": "San Rafael",
            "lat": -32.82910156, "lon": -70.60289764,
            "cap_kwp": 2985.84, "cap_kw": 3000.0,
            "pr_objetivo": 77.0, "disp_objetivo": 99.0,
            "datasources": {}
        }
    }
}

def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, encoding="utf-8") as f:
            return json.load(f)
    return DEFAULT_CONFIG

def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)

def build_hourly_csv(data, planta_nombre="Planta"):
    hourly = data["hourly"]
    out    = io.StringIO()
    w      = csv.writer(out)
    w.writerow(["planta","fecha","hora","ghi_wm2","dni_wm2","irr_difusa_wm2","temperatura_c","nubosidad_pct","prob_lluvia_pct"])
    for i, ts in enumerate(hourly["time"]):
        ghi = hourly["shortwave_radiation"][i]
        if not ghi or ghi <= 0: continue
        fecha, hora = ts.split("T")
        w.writerow([planta_nombre, fecha, hora,
            round(ghi,2), round(hourly["direct_normal_irradiance"][i] or 0,2),
            round(hourly["diffuse_radiation"][i] or 0,2),
            round(hourly["temperature_2m"][i] or 0,1),
            hourly["cloud_cover"][i] or 0,
            hourly["precipitation_probability"][i] or 0])
    return out.getvalue()

def build_daily_csv(data, planta_nombre="Planta"):
    daily = data["daily"]
    out   = io.StringIO()
    w     = csv.writer(out)
    w.writerow(["planta","fecha","ghi_kwh_m2","temperatura_max_c","temperatura_min_c","nubosidad_media_pct","precipitacion_mm","sunrise","sunset"])
    for i, fecha in enumerate(daily["time"]):
        ghi_kwh = round((daily["shortwave_radiation_sum"][i] or 0)/3.6, 2)
        sunrise = daily["sunrise"][i][11:16] if daily["sunrise"][i] else ""
        sunset  = daily["sunset"][i][11:16]  if daily["sunset"][i]  else ""
        w.writerow([planta_nombre, fecha, ghi_kwh,
            round(daily["temperature_2m_max"][i] or 0,1),
            round(daily["temperature_2m_min"][i] or 0,1),
            daily["cloud_cover_mean"][i] or 0,
            round(daily["precipitation_sum"][i] or 0,2),
            sunrise, sunset])
    return out.getvalue()

DASHBOARD_HTML = '''<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Andes Solar — Dashboard</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Segoe UI',Arial,sans-serif;background:#f0f2f5;color:#222}
.hdr{background:#0d1b4b;color:#fff;padding:14px 28px;display:flex;align-items:center;justify-content:space-between}
.hdr h1{font-size:18px;font-weight:600}
.hdr p{font-size:11px;opacity:.7;margin-top:2px}
.nav{background:#0d1b4b;border-top:1px solid rgba(255,255,255,.1);display:flex;gap:2px;padding:0 24px}
.tab{padding:10px 18px;font-size:12px;color:rgba(255,255,255,.6);cursor:pointer;border-bottom:3px solid transparent}
.tab:hover{color:#fff}
.tab.active{color:#fff;border-bottom-color:#2eb89a}
.page{display:none;padding:20px 24px}
.page.active{display:block}
.kgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin-bottom:20px}
.kpi{background:#fff;border:1px solid #dde3ef;border-radius:10px;padding:16px;text-align:center}
.kval{font-size:24px;font-weight:700;color:#111}
.klbl{font-size:11px;color:#6b7280;margin-top:4px}
.card{background:#fff;border:1px solid #dde3ef;border-radius:10px;overflow:hidden;margin-bottom:16px}
.card-hdr{background:#0d1b4b;color:#fff;padding:9px 16px;font-size:12px;font-weight:600}
.card-body{padding:16px}
table{width:100%;border-collapse:collapse;font-size:12px}
thead th{background:#0d1b4b;color:#fff;padding:8px 12px;text-align:left;font-size:11px}
tbody tr:nth-child(even){background:#f8f9fc}
tbody tr:hover{background:#eef3ff;cursor:pointer}
tbody td{padding:8px 12px;border-bottom:1px solid #e8ecf5}
.badge{display:inline-flex;align-items:center;gap:4px;padding:2px 8px;border-radius:20px;font-size:10px;font-weight:600}
.b-ok{background:#E1F5EE;color:#0F6E56}
.b-warn{background:#FAEEDA;color:#854F0B}
.b-off{background:#f1efe8;color:#5f5e5a}
.b-red{background:#FCEBEB;color:#A32D2D}
.sel{padding:6px 12px;border:1px solid #dde3ef;border-radius:6px;font-size:12px;background:#fff;color:#222}
.btn{padding:7px 16px;border:1px solid #dde3ef;border-radius:6px;cursor:pointer;font-size:12px;background:#fff;color:#222}
.btn:hover{background:#f0f2f5}
.btn-primary{background:#2eb89a;color:#fff;border-color:#2eb89a}
.btn-primary:hover{background:#1D9E75}
.loading{text-align:center;padding:40px;color:#888;font-size:13px}
</style>
</head>
<body>
<div class="hdr">
  <div><h1>☀ Andes Solar — Dashboard</h1><p>GPM Plus API + Open-Meteo · Tiempo real</p></div>
  <div style="display:flex;gap:10px;align-items:center">
    <select class="sel" id="plant-sel" onchange="plantaChange()"></select>
    <button class="btn btn-primary" onclick="refresh()">↻ Actualizar</button>
  </div>
</div>
<div class="nav">
  <div class="tab active" onclick="showTab(0,this)">Portafolio</div>
  <div class="tab" onclick="showTab(1,this)">Planta</div>
  <div class="tab" onclick="showTab(2,this)">Meteorología</div>
  <div class="tab" onclick="showTab(3,this)">Exportar</div>
</div>

<!-- PORTAFOLIO -->
<div class="page active" id="p0">
  <div class="kgrid" id="port-kpis"></div>
  <div class="card">
    <div class="card-hdr">Todas las plantas — datos de ayer</div>
    <table><thead><tr><th>Planta</th><th>kWp</th><th>Estado</th><th>Energía ayer</th><th>PR</th><th>Disponibilidad</th><th>Alertas</th></tr></thead>
    <tbody id="port-table"><tr><td colspan="7" class="loading">Cargando...</td></tr></tbody>
    </table>
  </div>
</div>

<!-- PLANTA -->
<div class="page" id="p1">
  <div class="kgrid" id="planta-kpis"></div>
  <div class="card">
    <div class="card-hdr">Pronóstico irradiancia 7 días</div>
    <div class="card-body"><canvas id="chart-ghi" height="120"></canvas></div>
  </div>
  <div class="card">
    <div class="card-hdr">Temperatura horaria hoy</div>
    <div class="card-body"><canvas id="chart-temp" height="100"></canvas></div>
  </div>
</div>

<!-- METEO -->
<div class="page" id="p2">
  <div class="card">
    <div class="card-hdr">Pronóstico 7 días</div>
    <table><thead><tr><th>Fecha</th><th>GHI [kWh/m²]</th><th>T° max/min</th><th>Nubosidad</th><th>Precip [mm]</th><th>Condición</th><th>Salida sol</th></tr></thead>
    <tbody id="meteo-table"></tbody></table>
  </div>
  <div class="card">
    <div class="card-hdr">Irradiancia horaria hoy</div>
    <div class="card-body"><canvas id="chart-rad" height="120"></canvas></div>
  </div>
</div>

<!-- EXPORTAR -->
<div class="page" id="p3">
  <div class="card">
    <div class="card-hdr">Descargar datos</div>
    <div class="card-body" style="display:flex;flex-direction:column;gap:12px">
      <div style="font-size:13px;color:#444;line-height:1.7">
        Descarga los datos meteorológicos en CSV para importar en Power BI u otras herramientas.
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap">
        <a id="link-horario" href="/csv/horario" class="btn btn-primary" download>⬇ CSV Horario (7 días)</a>
        <a id="link-diario" href="/csv/diario" class="btn" download>⬇ CSV Diario (resumen)</a>
      </div>
      <div style="font-size:11px;color:#888;margin-top:8px">
        Para Power BI: Obtener datos → Web → pega la URL del endpoint
      </div>
    </div>
  </div>
</div>

<script>
let charts={}, meteoData=null, curPlanta='san_rafael';
const DOMAIN = window.location.origin;

async function init(){
  const resp = await fetch('/api/plantas');
  const plantas = await resp.json();
  const sel = document.getElementById('plant-sel');
  sel.innerHTML = Object.entries(plantas).map(([k,v])=>`<option value="${k}">${v}</option>`).join('');
  loadPortfolio();
  loadMeteo();
}

async function loadPortfolio(){
  document.getElementById('port-table').innerHTML='<tr><td colspan="7" class="loading">Cargando datos GPM...</td></tr>';
  try{
    const resp = await fetch('/api/portafolio');
    const data = await resp.json();
    renderPortfolio(data);
  }catch(e){
    document.getElementById('port-table').innerHTML=`<tr><td colspan="7" class="loading">Sin datos GPM — configura las credenciales en Railway</td></tr>`;
    renderPortfolioMock();
  }
}

function renderPortfolioMock(){
  document.getElementById('port-kpis').innerHTML=`
    <div class="kpi"><div class="kval">—</div><div class="klbl">Energía total [MWh]</div></div>
    <div class="kpi"><div class="kval">—</div><div class="klbl">PR promedio</div></div>
    <div class="kpi"><div class="kval">—</div><div class="klbl">Alertas activas</div></div>
    <div class="kpi"><div class="kval">8</div><div class="klbl">Plantas monitoreadas</div></div>`;
}

function renderPortfolio(data){
  document.getElementById('port-kpis').innerHTML=`
    <div class="kpi"><div class="kval">${fmt(data.total_mwh,1)}</div><div class="klbl">Energía total [MWh]</div></div>
    <div class="kpi"><div class="kval">${fmtpct(data.pr_promedio)}</div><div class="klbl">PR promedio</div></div>
    <div class="kpi"><div class="kval" style="color:${data.total_alertas>0?'#A32D2D':'#0F6E56'}">${data.total_alertas}</div><div class="klbl">Alertas activas</div></div>
    <div class="kpi"><div class="kval">${data.plantas_ok}/${data.n_plantas}</div><div class="klbl">Plantas operando</div></div>`;
  const rows = Object.values(data.plantas||{}).map(p=>{
    if(p.error) return `<tr><td>${p.nombre}</td><td>—</td><td><span class="badge b-off">Sin datos</span></td><td>—</td><td>—</td><td>—</td><td>—</td></tr>`;
    const disp=p.disponibilidad;
    const badge=disp>=99?'<span class="badge b-ok">● Operando</span>':disp>=95?'<span class="badge b-warn">⚠ Alerta</span>':'<span class="badge b-off">— Offline</span>';
    const alr=p.alertas_activas>0?`<span class="badge b-red">${p.alertas_activas}</span>`:'<span style="color:#888">—</span>';
    return `<tr onclick="selectPlanta('${p.planta_key}')">
      <td><b>${p.nombre}</b></td>
      <td>${p.cap_kwp?.toFixed(0)||'—'}</td>
      <td>${badge}</td>
      <td>${fmt(p.energia_mwh,2)} MWh</td>
      <td>${fmtpct(p.pr)}</td>
      <td>${fmtpct(p.disponibilidad)}</td>
      <td>${alr}</td></tr>`;
  }).join('');
  document.getElementById('port-table').innerHTML=rows||'<tr><td colspan="7" class="loading">Sin datos</td></tr>';
}

async function loadMeteo(){
  try{
    const resp = await fetch(`/api/meteo/${curPlanta}`);
    meteoData  = await resp.json();
    renderMeteo();
    renderPlantaMeteo();
  }catch(e){ console.error('Meteo error',e); }
}

function renderMeteo(){
  if(!meteoData) return;
  const d=meteoData.daily;
  const rows=d.time.map((t,i)=>{
    const ghi=((d.shortwave_radiation_sum[i]||0)/3.6).toFixed(1);
    const cond=condicion(d.cloud_cover_mean[i],d.precipitation_sum[i]||0);
    const sun=d.sunrise[i]?.split('T')[1]?.slice(0,5)||'—';
    return `<tr><td>${t}</td><td><b>${ghi}</b></td><td>${d.temperature_2m_max[i]}/${d.temperature_2m_min[i]} °C</td><td>${d.cloud_cover_mean[i]}%</td><td>${(d.precipitation_sum[i]||0).toFixed(1)}</td><td>${cond}</td><td>${sun}</td></tr>`;
  }).join('');
  document.getElementById('meteo-table').innerHTML=rows;
  // Chart irradiancia horaria
  const today=d.time[0];
  const hrs=meteoData.hourly;
  const idxs=hrs.time.map((t,i)=>({t,i})).filter(x=>x.t.startsWith(today)&&hrs.shortwave_radiation[x.i]>0);
  const lbls=idxs.map(x=>x.t.split('T')[1]);
  const ghiH=idxs.map(x=>hrs.shortwave_radiation[x.i]);
  destroyChart('chart-rad');
  charts['chart-rad']=new Chart(document.getElementById('chart-rad'),{
    type:'bar',data:{labels:lbls,datasets:[{label:'GHI [W/m²]',data:ghiH,backgroundColor:'#BA7517',borderRadius:2}]},
    options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{x:{ticks:{font:{size:9},maxTicksLimit:8}},y:{ticks:{font:{size:10}}}}}
  });
}

function renderPlantaMeteo(){
  if(!meteoData) return;
  const d=meteoData.daily;
  const ghis=d.time.map((_,i)=>((d.shortwave_radiation_sum[i]||0)/3.6).toFixed(1));
  const tmaxs=d.temperature_2m_max;
  const today=d.time[0];
  const hrs=meteoData.hourly;
  const idxs=hrs.time.map((t,i)=>({t,i})).filter(x=>x.t.startsWith(today));
  const ghi0=((d.shortwave_radiation_sum[0]||0)/3.6).toFixed(1);

  document.getElementById('planta-kpis').innerHTML=`
    <div class="kpi"><div class="kval">${ghi0}</div><div class="klbl">GHI hoy [kWh/m²]</div></div>
    <div class="kpi"><div class="kval">${d.temperature_2m_max[0]}°C</div><div class="klbl">T° máxima hoy</div></div>
    <div class="kpi"><div class="kval">${d.temperature_2m_min[0]}°C</div><div class="klbl">T° mínima hoy</div></div>
    <div class="kpi"><div class="kval">${d.cloud_cover_mean[0]}%</div><div class="klbl">Nubosidad media</div></div>`;

  destroyChart('chart-ghi');
  charts['chart-ghi']=new Chart(document.getElementById('chart-ghi'),{
    type:'bar',data:{labels:d.time,datasets:[
      {label:'GHI [kWh/m²]',data:ghis,backgroundColor:'#BA7517',borderRadius:3,yAxisID:'y'},
      {label:'T° max [°C]',data:tmaxs,type:'line',borderColor:'#E24B4A',backgroundColor:'transparent',pointRadius:3,yAxisID:'y2'}
    ]},
    options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{labels:{font:{size:10}}}},
      scales:{y:{title:{display:true,text:'kWh/m²',font:{size:10}}},y2:{position:'right',title:{display:true,text:'°C',font:{size:10}},grid:{drawOnChartArea:false}}}}
  });

  destroyChart('chart-temp');
  charts['chart-temp']=new Chart(document.getElementById('chart-temp'),{
    type:'line',data:{labels:idxs.map(x=>x.t.split('T')[1]),datasets:[{
      label:'T° [°C]',data:idxs.map(x=>hrs.temperature_2m[x.i]),
      borderColor:'#E24B4A',backgroundColor:'rgba(226,75,74,.08)',fill:true,pointRadius:2,tension:.3
    }]},
    options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},
      scales:{x:{ticks:{font:{size:9},maxTicksLimit:8}},y:{ticks:{font:{size:10},callback:v=>v+'°'}}}}
  });
}

function selectPlanta(key){
  curPlanta=key;
  document.getElementById('plant-sel').value=key;
  showTab(1,document.querySelectorAll('.tab')[1]);
  loadMeteo();
}
function plantaChange(){ curPlanta=document.getElementById('plant-sel').value; loadMeteo(); }
function refresh(){ loadPortfolio(); loadMeteo(); }
function destroyChart(id){ if(charts[id]){charts[id].destroy();delete charts[id];} }
function fmt(v,d=1){ if(v==null||v===undefined)return'—'; return Number(v).toLocaleString('es-CL',{minimumFractionDigits:d,maximumFractionDigits:d}); }
function fmtpct(v){ if(v==null)return'—'; return v.toFixed(1)+'%'; }
function condicion(cloud,precip){
  if(precip>0.5)return'🌧 Lluvia';
  if(cloud>70)return'☁️ Nublado';
  if(cloud>30)return'⛅ Parcial';
  return'☀️ Despejado';
}
function showTab(idx,btn){
  document.querySelectorAll('.tab').forEach(t=>t.classList.remove('active'));
  btn.classList.add('active');
  document.querySelectorAll('.page').forEach((p,i)=>p.classList.toggle('active',i===idx));
}

init();
</script>
</body>
</html>'''

class Handler(BaseHTTPRequestHandler):
    def log_message(self, f, *a): pass

    def send_csv(self, content, filename):
        b=content.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type","text/csv; charset=utf-8")
        self.send_header("Content-Disposition",f'attachment; filename="{filename}"')
        self.send_header("Access-Control-Allow-Origin","*")
        self.end_headers(); self.wfile.write(b)

    def send_json(self, obj, status=200):
        b=json.dumps(obj,ensure_ascii=False,default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin","*")
        self.end_headers(); self.wfile.write(b)

    def send_html(self, content):
        b=content.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        cfg   = load_config()
        hoy   = datetime.now().strftime("%Y-%m-%d")
        path  = self.path.split("?")[0]

        if path == "/" or path == "/dashboard":
            self.send_html(DASHBOARD_HTML)

        elif path == "/csv/horario":
            p    = list(cfg["plantas"].values())[0]
            data = get_forecast(p["lat"], p["lon"])
            self.send_csv(build_hourly_csv(data, p["nombre"]), f"meteo_horario_{hoy}.csv")

        elif path == "/csv/diario":
            p    = list(cfg["plantas"].values())[0]
            data = get_forecast(p["lat"], p["lon"])
            self.send_csv(build_daily_csv(data, p["nombre"]), f"meteo_diario_{hoy}.csv")

        elif path == "/api/plantas":
            self.send_json({k: v["nombre"] for k,v in cfg["plantas"].items()})

        elif path.startswith("/api/meteo/"):
            key = path.split("/api/meteo/")[1]
            p   = cfg["plantas"].get(key, list(cfg["plantas"].values())[0])
            try:
                data = get_forecast(p["lat"], p["lon"])
                self.send_json(data)
            except Exception as e:
                self.send_json({"error": str(e)}, 500)

        elif path == "/api/portafolio":
            try:
                from gpm import get_portfolio_summary
                data = get_portfolio_summary()
                self.send_json(data)
            except Exception as e:
                self.send_json({"error": str(e)}, 500)

        elif path == "/config":
            self.send_json(cfg)

        elif path == "/health":
            self.send_json({"status": "ok", "timestamp": datetime.now().isoformat()})

        else:
            self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        if self.path == "/config":
            length = int(self.headers.get("Content-Length",0))
            body   = self.rfile.read(length)
            try:
                save_config(json.loads(body))
                self.send_json({"status": "ok"})
            except Exception as e:
                self.send_json({"error": str(e)}, 400)
        else:
            self.send_json({"error": "Not found"}, 404)

def run_server(port=8080):
    server = HTTPServer(("0.0.0.0", port), Handler)
    print(f"Servidor web en puerto {port}")
    server.serve_forever()
