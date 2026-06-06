import requests
import re
import os
import tempfile
import smtplib
import logging
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
import urllib3

import pdfplumber

from database import get_config, guardar_resolucion, existe_resolucion, set_monitor_status

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
logger = logging.getLogger(__name__)

# Intentar importar pytesseract (opcional — puede no estar en Railway)
try:
    import pytesseract
    OCR_DISPONIBLE = True
except ImportError:
    OCR_DISPONIBLE = False
    logger.warning("pytesseract no disponible — se usará solo extracción de texto nativa")


def extraer_texto(pdf_path: str) -> str:
    texto = ""
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for pagina in pdf.pages:
                contenido = pagina.extract_text()
                if contenido:
                    texto += contenido
                elif OCR_DISPONIBLE:
                    im = pagina.to_image(resolution=200).original
                    texto += pytesseract.image_to_string(im, lang="spa")
    except Exception as e:
        logger.error(f"Error extrayendo texto del PDF: {e}")
    return texto


def extraer_datos(texto_pdf: str):
    # Número de resolución
    match_resolucion = re.search(r"RES[-\s]*\d{4}-\d{5,7}(?:-\d+)?", texto_pdf)
    if not match_resolucion:
        match_resolucion = re.search(r"Resolución\s+No\.?\s*\d+", texto_pdf, re.IGNORECASE)
    if not match_resolucion:
        match_resolucion = re.search(r"RESOLUCIÓN\s+NÚMERO.*", texto_pdf)
    numero = match_resolucion.group(0).strip() if match_resolucion else "No encontrado"

    # Fecha
    match_fecha = re.search(r"\d{1,2}\s+de\s+\w+\s+de\s+\d{4}", texto_pdf, re.IGNORECASE)
    fecha = match_fecha.group(0) if match_fecha else "No encontrada"

    # Nombramiento
    match_nom = re.search(r"(la señora|el señor)\s+([A-ZÁÉÍÓÚÑ\s]+?)(?=,)", texto_pdf)
    nombramiento = match_nom.group(2).strip() if match_nom else "No encontrado"

    # Insubsistencia
    match_ins = re.search(
        r"insubsistente.*?(la señora|el señor)\s+([A-ZÁÉÍÓÚÑ\s]+?)(?=,)",
        texto_pdf, re.IGNORECASE
    )
    insubsistencia = match_ins.group(2).strip() if match_ins else "No encontrado"

    # Comunicación (artículo sexto)
    match_comunicacion = re.search(
        r"ARTÍCULO\s+SEXTO.*?(Comunicación.*?|COMUNICAR.*?|Comunicar la presente resolución.*?|Comunicar.*?)(?=ARTÍCULO|\Z)",
        texto_pdf,
        re.DOTALL | re.IGNORECASE
    )
    comunicacion = match_comunicacion.group(0).strip() if match_comunicacion else "No encontrado"

    return numero, fecha, nombramiento, insubsistencia, comunicacion


def enviar_correo(cfg: dict, asunto: str, cuerpo: str, pdf_path: str):
    msg = MIMEMultipart()
    msg["From"] = cfg["email_user"]
    msg["To"] = cfg["email_to"]
    msg["Cc"] = cfg.get("email_cc", "")
    msg["Subject"] = asunto
    msg.attach(MIMEText(cuerpo, "plain"))

    try:
        with open(pdf_path, "rb") as f:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(f.read())
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", f"attachment; filename={os.path.basename(pdf_path)}")
        msg.attach(part)
    except Exception as e:
        logger.warning(f"No se pudo adjuntar el PDF: {e}")

    try:
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        server.login(cfg["email_user"], cfg["email_pass"])
        destinatarios = [cfg["email_to"]]
        if cfg.get("email_cc"):
            destinatarios.append(cfg["email_cc"])
        server.sendmail(cfg["email_user"], destinatarios, msg.as_string())
        server.quit()
        logger.info(f"✅ Correo enviado: {asunto}")
    except Exception as e:
        logger.error(f"Error al enviar correo: {e}")


def enviar_push_notification(token: str, titulo: str, cuerpo: str, data: dict = None):
    """Envía push notification via Expo Push API"""
    if not token or not token.startswith("ExponentPushToken"):
        logger.warning("Token de Expo Push no configurado o inválido")
        return
    try:
        payload = {
            "to": token,
            "title": titulo,
            "body": cuerpo,
            "sound": "default",
            "data": data or {},
        }
        resp = requests.post(
            "https://exp.host/--/api/v2/push/send",
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=10,
        )
        logger.info(f"Push notification enviada: {resp.status_code} {resp.text}")
    except Exception as e:
        logger.error(f"Error enviando push notification: {e}")


def check_page():
    cfg = get_config()
    url = cfg.get("url", "https://servicios.supernotariado.gov.co/resoluciones.html")
    fecha_minima_str = cfg.get("fecha_minima", "2026-05-10")
    expo_token = cfg.get("expo_push_token", "")

    try:
        fecha_minima = datetime.strptime(fecha_minima_str, "%Y-%m-%d")
    except:
        fecha_minima = datetime(2026, 5, 10)

    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    set_monitor_status(ultima_revision=ahora)

    try:
        response = requests.get(url, verify=False, timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        enlaces_pdf = []
        for bloque in soup.find_all(["div", "tr", "td", "p"]):
            texto_bloque = bloque.get_text().lower()
            match_fecha = re.search(r"(\d{4}-\d{2}-\d{2})", texto_bloque)
            fecha_valida = False
            if match_fecha:
                try:
                    fecha_res = datetime.strptime(match_fecha.group(1), "%Y-%m-%d")
                    if fecha_res > fecha_minima:
                        fecha_valida = True
                except:
                    pass

            if "nombramiento" in texto_bloque and fecha_valida:
                enlace = bloque.find("a", href=True)
                if enlace and enlace["href"].lower().endswith(".pdf"):
                    pdf_full_url = urljoin(url, enlace["href"])
                    if pdf_full_url not in enlaces_pdf:
                        enlaces_pdf.append(pdf_full_url)

        logger.info(f"PDFs de nombramiento encontrados: {len(enlaces_pdf)}")
        nuevas = []

        for pdf_url in enlaces_pdf:
            nombre_archivo = pdf_url.split("/")[-1]
            clave = nombre_archivo

            if existe_resolucion(clave):
                logger.info(f"Ya notificada: {clave}")
                continue

            try:
                pdf_response = requests.get(pdf_url, verify=False, timeout=20)
                pdf_response.raise_for_status()
            except Exception as e:
                logger.error(f"No se pudo descargar {pdf_url}: {e}")
                continue

            # Guardar PDF temporal
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                tmp.write(pdf_response.content)
                pdf_path = tmp.name

            try:
                texto_pdf = extraer_texto(pdf_path)
                numero, fecha, nombramiento, insubsistencia, comunicacion = extraer_datos(texto_pdf)

                # Guardar en DB
                guardado = guardar_resolucion(
                    clave=clave,
                    numero=numero,
                    fecha=fecha,
                    nombramiento=nombramiento,
                    insubsistencia=insubsistencia,
                    comunicacion=comunicacion,
                    pdf_url=pdf_url,
                )

                if guardado:
                    nuevas.append(clave)
                    cuerpo_email = (
                        f"📄 Resolución de NOMBRAMIENTO detectada\n"
                        f"Número: {numero}\n"
                        f"Fecha: {fecha}\n"
                        f"Nombramiento: {nombramiento}\n"
                        f"Insubsistencia: {insubsistencia}\n"
                        f"COMUNICACIÓN: {comunicacion}"
                    )
                    # Enviar correo
                    if cfg.get("email_pass"):
                        enviar_correo(cfg, "Nueva resolución de nombramiento", cuerpo_email, pdf_path)

                    # Enviar push notification
                    enviar_push_notification(
                        token=expo_token,
                        titulo="🏛️ Nueva resolución de nombramiento",
                        cuerpo=f"{numero} — {nombramiento}",
                        data={"clave": clave, "numero": numero},
                    )
                    logger.info(f"✅ Nueva resolución guardada y notificada: {clave}")
            finally:
                os.unlink(pdf_path)

        if not nuevas:
            logger.info("🔍 Sin resoluciones nuevas en esta revisión")
        else:
            logger.info(f"📬 {len(nuevas)} resoluciones nuevas encontradas: {nuevas}")

    except Exception as e:
        logger.error(f"Error en check_page: {e}")
