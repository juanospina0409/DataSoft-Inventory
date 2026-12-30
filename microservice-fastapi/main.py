import os
from pathlib import Path

from clients import brevo, gemini
from domain.auditoria import SEAL_ALERT, Bloque, cadena_es_valida
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pdf_report import build_pdf_buffer
from request_logging import assign_request_id, configure_logging, logger
from schemas import AISuggestDTO, EmailSendDTO
from seguridad import Sesion, UncheckedSession, consumir_uso, fetch_audit_chain, fetch_products
from service_errors import (
    ServiceError,
    report_invalid_request,
    report_service_error,
    report_unexpected_errors,
    require_setting,
)

configure_logging()

# El archivo .env está en la raíz del proyecto. En producción no existe: se usan las variables del entorno
ENV_PATH = Path(__file__).resolve().parent.parent / '.env'
if load_dotenv(ENV_PATH):
    logger.info('Loaded .env file from %s', ENV_PATH)

# Every protected route needs Django: without its URL it is better not to start, so that
# the hosting keeps the previous version running
require_setting('BACKEND_URL')

app = FastAPI(title='Microservicio de Reportes e Integración', version='1.0.0')

app.add_exception_handler(ServiceError, report_service_error)
app.add_exception_handler(RequestValidationError, report_invalid_request)

# The last one added runs first: the request ID must exist before an error is reported.
# Added before CORS so that unexpected errors also carry the CORS headers and the browser can read them
app.middleware('http')(report_unexpected_errors)
app.middleware('http')(assign_request_id)

# Solo el frontend puede llamar a este servicio desde un navegador
# (las vistas previas de Vercel de este proyecto también cuentan)
CORS_ORIGENES = os.getenv(
    'CORS_ORIGENES', 'https://datasoft-inventory.vercel.app,http://localhost:3000,http://127.0.0.1:3000'
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGENES.split(','),
    allow_origin_regex=r'https://datasoft-inventory-[a-z0-9-]+-dev-rok\.vercel\.app',
    allow_methods=['GET', 'POST'],
    allow_headers=['Authorization', 'Content-Type', 'X-Equipo'],
    # Seconds that the browser remembers these permissions (Chrome's maximum) instead of asking again
    max_age=7200,
)

# La página muestra los más recientes; la verificación siempre recorre toda la cadena
BLOQUES_VISIBLES = 50


@app.get('/health')
def health_check():
    return {'status': 'healthy'}


@app.get('/')
def read_root():
    return {'name': 'FastAPI Microservice', 'status': 'Running'}


# The PDF and the email read the products from Django. If the browser sent them, anyone
# with an account could email a document with made-up content from our address.
@app.post('/api/micro/pdf/generate')
def generate_pdf(sesion: Sesion):
    return StreamingResponse(
        build_pdf_buffer(fetch_products(sesion)),
        media_type='application/pdf',
        headers={'Content-Disposition': 'attachment; filename=reporte_inventario.pdf'},
    )


@app.post('/api/micro/email/send-pdf')
def send_pdf(dto: EmailSendDTO, request: Request, sesion: Sesion):
    api_key = require_setting('BREVO_API_KEY')
    pdf = build_pdf_buffer(fetch_products(sesion)).getvalue()
    # Last, so that a failure of our own does not use up a daily attempt
    restantes = consumir_uso('correo', request, sesion)
    brevo.send_report(api_key, dto.email, pdf)
    return {
        'status': 'success',
        'message': f'Reporte enviado exitosamente al correo {dto.email}. Envíos restantes hoy: {restantes}.',
    }


@app.post('/api/micro/ai/suggest')
def ai_suggest_description(dto: AISuggestDTO, request: Request, sesion: Sesion):
    api_key = require_setting('GEMINI_API_KEY')
    restantes = consumir_uso('ia', request, sesion)
    return {
        'suggested': gemini.suggest_description(api_key, dto.nombre, dto.caracteristicas),
        'restantes': restantes,
    }


# Libro Criptográfico de Auditoría (Blockchain)
@app.get('/api/micro/blockchain/ledger')
def get_blockchain_ledger(sesion: UncheckedSession):
    """Verifica la cadena completa que escribe Django y devuelve los bloques más recientes."""
    bloques, sealed = fetch_audit_chain(sesion)
    cadena = [Bloque(**bloque) for bloque in bloques]
    return {
        'chain': cadena[-BLOQUES_VISIBLES:],
        'is_valid': sealed and cadena_es_valida(cadena),
        'length': len(cadena),
        'alerts': sum(bloque.action == SEAL_ALERT for bloque in cadena),
    }
