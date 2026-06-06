# Monitor Supernotariado — Backend

API REST en FastAPI que reemplaza el script Python, corre 24/7 en Railway.

## Endpoints

| Método | Ruta | Descripción |
|--------|------|-------------|
| GET | `/` | Health check |
| GET | `/resoluciones` | Historial de resoluciones detectadas |
| GET | `/status` | Estado del monitor (activo, última revisión, total) |
| GET | `/config` | Ver configuración actual |
| PUT | `/config` | Actualizar email, fecha mínima, intervalo |
| POST | `/monitor/activar` | Activar el monitoreo |
| POST | `/monitor/pausar` | Pausar el monitoreo |
| POST | `/monitor/ejecutar-ahora` | Forzar revisión inmediata |

---

## Despliegue en Railway (paso a paso)

### 1. Crear cuenta en Railway
Entra a https://railway.app y regístrate con GitHub.

### 2. Nuevo proyecto
- Click en **"New Project"**
- Selecciona **"Deploy from GitHub repo"**
- Sube este código a un repo en GitHub (puede ser privado)

### 3. Variables de entorno
En Railway > tu proyecto > **Variables**, agrega:

```
EMAIL_USER=josedavid.345.jddf@gmail.com
EMAIL_PASS=vllb qgru jzni zplw
EMAIL_TO=jddftdm@gmail.com
EMAIL_CC=josedavid345@yahoo.es
FECHA_MINIMA=2026-05-10
INTERVALO_MINUTOS=5
DB_PATH=/tmp/monitor.db
EXPO_PUSH_TOKEN=          ← lo agregas después desde la app
```

### 4. Railway detecta el Procfile automáticamente
El servidor arranca con:
```
uvicorn main:app --host 0.0.0.0 --port $PORT
```

### 5. Obtener la URL pública
Railway te da una URL tipo:
```
https://monitor-supernotariado-production.up.railway.app
```
**Guarda esta URL** — la necesitas para configurar la app React Native.

---

## Prueba local

```bash
pip install -r requirements.txt
uvicorn main:app --reload
# Abre http://localhost:8000/docs
```

---

## Notas importantes

- **pytesseract / OCR**: no está en requirements.txt porque Railway no tiene Tesseract instalado por defecto. El script funciona sin OCR para PDFs con texto nativo (la mayoría de los de Supernotariado).
- **Base de datos**: se usa SQLite en `/tmp/monitor.db`. En Railway `/tmp` se resetea al reiniciar; si quieres persistencia total, agrega un PostgreSQL gratuito desde Railway y cambia `database.py` para usar `psycopg2`.
- **Gmail App Password**: asegúrate de usar la contraseña de aplicación (16 caracteres), no tu contraseña normal.
