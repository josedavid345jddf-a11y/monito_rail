import sqlite3
import json
import os
from datetime import datetime

DB_PATH = os.environ.get("DB_PATH", "monitor.db")

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_conn()
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS resoluciones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            clave TEXT UNIQUE NOT NULL,
            numero TEXT,
            fecha TEXT,
            nombramiento TEXT,
            insubsistencia TEXT,
            comunicacion TEXT,
            pdf_url TEXT,
            detectada_en TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS config (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS monitor_status (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)

    # Config por defecto
    defaults = {
        "email_to": os.environ.get("EMAIL_TO", "jddftdm@gmail.com"),
        "email_cc": os.environ.get("EMAIL_CC", "josedavid345@yahoo.es"),
        "email_user": os.environ.get("EMAIL_USER", "josedavid.345.jddf@gmail.com"),
        "email_pass": os.environ.get("EMAIL_PASS", ""),
        "fecha_minima": os.environ.get("FECHA_MINIMA", "2026-05-10"),
        "intervalo_minutos": os.environ.get("INTERVALO_MINUTOS", "5"),
        "url": "https://servicios.supernotariado.gov.co/resoluciones.html",
        "expo_push_token": os.environ.get("EXPO_PUSH_TOKEN", ""),
    }
    for k, v in defaults.items():
        c.execute("INSERT OR IGNORE INTO config (key, value) VALUES (?, ?)", (k, str(v)))

    # Status por defecto
    c.execute("INSERT OR IGNORE INTO monitor_status (key, value) VALUES ('activo', 'true')")
    c.execute("INSERT OR IGNORE INTO monitor_status (key, value) VALUES ('ultima_revision', '')")
    c.execute("INSERT OR IGNORE INTO monitor_status (key, value) VALUES ('total_encontradas', '0')")

    conn.commit()
    conn.close()

def get_config() -> dict:
    conn = get_conn()
    rows = conn.execute("SELECT key, value FROM config").fetchall()
    conn.close()
    cfg = {r["key"]: r["value"] for r in rows}
    # Convertir intervalo a int
    if "intervalo_minutos" in cfg:
        cfg["intervalo_minutos"] = int(cfg["intervalo_minutos"])
    return cfg

def save_config(cfg: dict):
    conn = get_conn()
    for k, v in cfg.items():
        conn.execute("INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)", (k, str(v)))
    conn.commit()
    conn.close()

def get_monitor_status() -> dict:
    conn = get_conn()
    rows = conn.execute("SELECT key, value FROM monitor_status").fetchall()
    conn.close()
    status = {r["key"]: r["value"] for r in rows}
    status["activo"] = status.get("activo", "true") == "true"
    status["total_encontradas"] = int(status.get("total_encontradas", 0))
    return status

def set_monitor_status(activo: bool = None, ultima_revision: str = None, total_encontradas: int = None):
    conn = get_conn()
    if activo is not None:
        conn.execute("INSERT OR REPLACE INTO monitor_status (key, value) VALUES ('activo', ?)", (str(activo).lower(),))
    if ultima_revision is not None:
        conn.execute("INSERT OR REPLACE INTO monitor_status (key, value) VALUES ('ultima_revision', ?)", (ultima_revision,))
    if total_encontradas is not None:
        conn.execute("INSERT OR REPLACE INTO monitor_status (key, value) VALUES ('total_encontradas', ?)", (str(total_encontradas),))
    conn.commit()
    conn.close()

def get_all_resoluciones() -> list:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM resoluciones ORDER BY detectada_en DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]

def existe_resolucion(clave: str) -> bool:
    conn = get_conn()
    row = conn.execute("SELECT id FROM resoluciones WHERE clave = ?", (clave,)).fetchone()
    conn.close()
    return row is not None

def guardar_resolucion(clave, numero, fecha, nombramiento, insubsistencia, comunicacion, pdf_url):
    conn = get_conn()
    try:
        conn.execute("""
            INSERT INTO resoluciones (clave, numero, fecha, nombramiento, insubsistencia, comunicacion, pdf_url)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (clave, numero, fecha, nombramiento, insubsistencia, comunicacion, pdf_url))
        conn.commit()
        # Actualizar total
        total = conn.execute("SELECT COUNT(*) FROM resoluciones").fetchone()[0]
        conn.close()
        set_monitor_status(total_encontradas=total)
        return True
    except sqlite3.IntegrityError:
        conn.close()
        return False
