from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from apscheduler.schedulers.background import BackgroundScheduler
from contextlib import asynccontextmanager
from database import init_db, get_all_resoluciones, get_config, save_config, get_monitor_status, set_monitor_status
from monitor import check_page
from models import ConfigUpdate
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler()

def scheduled_job():
    status = get_monitor_status()
    if status.get("activo", True):
        logger.info("⏰ Ejecutando monitoreo programado...")
        check_page()

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    config = get_config()
    intervalo = config.get("intervalo_minutos", 5)
    scheduler.add_job(scheduled_job, "interval", minutes=intervalo, id="monitor_job")
    scheduler.start()
    logger.info(f"✅ Scheduler iniciado — cada {intervalo} minutos")
    yield
    scheduler.shutdown()

app = FastAPI(title="Monitor Supernotariado API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return {"status": "ok", "message": "Monitor Supernotariado corriendo 🟢"}

@app.get("/resoluciones")
def listar_resoluciones():
    return get_all_resoluciones()

@app.get("/status")
def status():
    config = get_config()
    estado = get_monitor_status()
    return {
        "activo": estado.get("activo", True),
        "intervalo_minutos": config.get("intervalo_minutos", 5),
        "ultima_revision": estado.get("ultima_revision", None),
        "total_encontradas": estado.get("total_encontradas", 0),
    }

@app.post("/monitor/activar")
def activar():
    set_monitor_status(activo=True)
    if not scheduler.get_job("monitor_job"):
        config = get_config()
        intervalo = config.get("intervalo_minutos", 5)
        scheduler.add_job(scheduled_job, "interval", minutes=intervalo, id="monitor_job")
    return {"message": "Monitoreo activado ✅"}

@app.post("/monitor/pausar")
def pausar():
    set_monitor_status(activo=False)
    return {"message": "Monitoreo pausado ⏸️"}

@app.post("/monitor/ejecutar-ahora")
def ejecutar_ahora():
    estado = get_monitor_status()
    if not estado.get("activo", True):
        raise HTTPException(status_code=400, detail="El monitoreo está pausado. Actívalo primero.")
    check_page()
    return {"message": "Revisión ejecutada manualmente ✅"}

@app.get("/config")
def obtener_config():
    return get_config()

@app.put("/config")
def actualizar_config(data: ConfigUpdate):
    cfg = get_config()
    if data.email_to:
        cfg["email_to"] = data.email_to
    if data.email_cc:
        cfg["email_cc"] = data.email_cc
    if data.fecha_minima:
        cfg["fecha_minima"] = data.fecha_minima
    if data.intervalo_minutos:
        cfg["intervalo_minutos"] = data.intervalo_minutos
        # Reprogramar el job con nuevo intervalo
        if scheduler.get_job("monitor_job"):
            scheduler.reschedule_job("monitor_job", trigger="interval", minutes=data.intervalo_minutos)
    save_config(cfg)
    return {"message": "Configuración actualizada ✅", "config": cfg}
