import base64
import hashlib
import inspect
import io
import os
import re
import time
from pathlib import Path
from typing import Dict, List
from xml.sax.saxutils import escape

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from seguridad import Sesion, consumir_uso

# Cargar variables de entorno del archivo .env que está en la raíz
# Buscamos la raíz subiendo un nivel desde el directorio del microservicio
CURRENT_DIR = Path(__file__).resolve().parent
ROOT_DIR = CURRENT_DIR.parent
ENV_PATH = ROOT_DIR / '.env'
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(BASE_DIR)
load_dotenv(dotenv_path=os.path.join(PARENT_DIR, '.env'))

# Forzar la carga y comproba en consola si existe
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH)
    print(f'[FASTAPI INFO] Archivo .env cargado con éxito desde: {ENV_PATH}')
else:
    print(f'[FASTAPI WARNING] No se encontró el archivo .env en: {ENV_PATH}')

app = FastAPI(title='Microservicio de Reportes e Integración', version='1.0.0')

# Habilitar CORS para conectar con el frontend Next.js y Django
app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],  # En desarrollo permitir todos
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)


# ==========================================
# MODELOS DE TRANSFERENCIA DE DATOS (DTOs)
# ==========================================
class ProductoDTO(BaseModel):
    codigo: str
    nombre: str
    caracteristicas: str
    precios: Dict[str, float]
    cantidad: int
    empresa_nombre: str


class EmailSendDTO(BaseModel):
    email: str
    productos: List[ProductoDTO]


class AISuggestDTO(BaseModel):
    # El tope evita que una sola petición gaste miles de tokens
    nombre: str = Field(max_length=255)
    caracteristicas: str = Field(max_length=5000)


class TransactionDTO(BaseModel):
    action: str
    details: str


class Block(BaseModel):
    index: int
    timestamp: float
    action: str
    details: str
    previous_hash: str
    hash: str


# ==========================================
# REPORTLAB PDF GENERATION HELPER
# ==========================================
def _format_rich_text(text: str) -> str:
    """Escapa caracteres XML y convierte Markdown básico (**negrita**, viñetas) a etiquetas de ReportLab."""
    if not text:
        return ''
    safe = escape(str(text).strip())
    safe = safe.replace('\r\n', '\n').replace('\r', '\n')
    safe = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', safe)
    safe = re.sub(r'^[ \t]*[\*\-]\s+', '• ', safe, flags=re.MULTILINE)
    safe = re.sub(r'\s+\*\s+(?=<b>)', '\n• ', safe)
    safe = safe.replace('\n', '<br/>')
    safe = re.sub(r'(<br/>){3,}', '<br/><br/>', safe)
    return safe


def _format_precios(precios: Dict[str, float]) -> str:
    """Formatea cada moneda en una línea independiente con separadores de miles."""
    if not precios:
        return '—'
    lineas = []
    for moneda, val in precios.items():
        moneda_code = escape(str(moneda).upper())
        simbolo = '€' if moneda_code == 'EUR' else '$'
        valor_fmt = f'{int(val):,}' if float(val).is_integer() else f'{float(val):,.2f}'
        lineas.append(f'<b>{moneda_code}:</b> {simbolo}{valor_fmt}')
    return '<br/>'.join(lineas)


def build_pdf_buffer(productos: List[ProductoDTO]) -> io.BytesIO:
    """Genera un PDF horizontal organizado del inventario usando ReportLab."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.pdfgen import canvas
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    page_size = landscape(letter)
    margin = 36

    class NumberedCanvas(canvas.Canvas):
        """Canvas personalizado para dibujar el pie de página con numeración X de Y."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._saved_page_states = []

        def showPage(self):
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            num_pages = len(self._saved_page_states)
            for state in self._saved_page_states:
                self.__dict__.update(state)
                self._draw_footer(num_pages)
                super().showPage()
            super().save()

        def _draw_footer(self, page_count: int):
            self.saveState()
            width = page_size[0]
            self.setStrokeColor(colors.HexColor('#e2e8f0'))
            self.setLineWidth(0.5)
            self.line(margin, 30, width - margin, 30)
            self.setFont('Helvetica', 8)
            self.setFillColor(colors.HexColor('#64748b'))
            self.drawString(margin, 18, 'DataSoft Inventory — Reporte Consolidado de Inventario')
            self.drawRightString(width - margin, 18, f'Página {self._pageNumber} de {page_count}')
            self.restoreState()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=margin,
        leftMargin=margin,
        topMargin=margin,
        bottomMargin=42,
        title='Reporte General de Inventario',
    )
    story = []
    styles = getSampleStyleSheet()

    # Estilos tipográficos
    title_style = ParagraphStyle(
        'TitleStyle',
        parent=styles['Heading1'],
        fontSize=20,
        leading=24,
        textColor=colors.HexColor('#4f46e5'),
        spaceAfter=4,
    )

    subtitle_style = ParagraphStyle(
        'SubTitleStyle',
        parent=styles['Normal'],
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor('#64748b'),
        spaceAfter=12,
    )

    summary_label_style = ParagraphStyle(
        'SummaryLabel',
        parent=styles['Normal'],
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor('#64748b'),
        alignment=TA_CENTER,
    )

    summary_value_style = ParagraphStyle(
        'SummaryValue',
        parent=styles['Normal'],
        fontSize=12,
        leading=15,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#1e293b'),
        alignment=TA_CENTER,
    )

    table_header_style = ParagraphStyle(
        'TableHeader',
        parent=styles['Normal'],
        fontSize=9.5,
        leading=12,
        textColor=colors.white,
        fontName='Helvetica-Bold',
    )

    table_header_right_style = ParagraphStyle(
        'TableHeaderRight',
        parent=table_header_style,
        alignment=TA_RIGHT,
    )

    table_cell_style = ParagraphStyle(
        'TableCell',
        parent=styles['Normal'],
        fontSize=8.5,
        leading=11.5,
        textColor=colors.HexColor('#334155'),
    )

    table_cell_bold_style = ParagraphStyle(
        'TableCellBold',
        parent=table_cell_style,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#0f172a'),
    )

    table_cell_right_style = ParagraphStyle(
        'TableCellRight',
        parent=table_cell_bold_style,
        alignment=TA_RIGHT,
    )

    # Descontar el padding horizontal interno por defecto del Frame (6pt + 6pt) para evitar desbordes
    ancho_util = doc.width - 12

    story.append(Paragraph('Reporte General de Inventario', title_style))
    story.append(
        Paragraph(
            f'Fecha de generación: {time.strftime("%Y-%m-%d %H:%M:%S")} | Generado por: Sistema de Microservicios',
            subtitle_style,
        )
    )

    # Resumen ejecutivo
    total_empresas = len({p.empresa_nombre.strip() for p in productos if p.empresa_nombre.strip()})
    total_productos = len(productos)
    total_unidades = sum(p.cantidad for p in productos)

    summary_data = [
        [
            Paragraph('Empresas', summary_label_style),
            Paragraph('Productos Registrados', summary_label_style),
            Paragraph('Unidades Totales en Stock', summary_label_style),
        ],
        [
            Paragraph(str(total_empresas), summary_value_style),
            Paragraph(f'{total_productos:,}', summary_value_style),
            Paragraph(f'{total_unidades:,}', summary_value_style),
        ],
    ]
    summary_table = Table(summary_data, colWidths=[ancho_util / 3] * 3, hAlign='LEFT')
    summary_table.setStyle(
        TableStyle(
            [
                ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
                ('BOX', (0, 0), (-1, -1), 0.75, colors.HexColor('#cbd5e1')),
                ('LINEBEFORE', (1, 0), (2, -1), 0.5, colors.HexColor('#e2e8f0')),
                ('TOPPADDING', (0, 0), (-1, 0), 6),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 2),
                ('TOPPADDING', (0, 1), (-1, 1), 2),
                ('BOTTOMPADDING', (0, 1), (-1, 1), 7),
            ]
        )
    )
    story.append(summary_table)
    story.append(Spacer(1, 14))

    if not productos:
        story.append(Paragraph('No hay productos registrados en el inventario.', table_cell_style))
        doc.build(story, canvasmaker=NumberedCanvas)
        buffer.seek(0)
        return buffer

    PESO_POR_DEFECTO = 80

    columnas = [
        {
            'titulo': 'Empresa',
            'valor': lambda p: escape(p.empresa_nombre or ''),
            'peso': 90,
            'header_style': table_header_style,
            'cell_style': table_cell_bold_style,
        },
        {
            'titulo': 'Código',
            'valor': lambda p: escape(p.codigo or ''),
            'peso': 80,
            'header_style': table_header_style,
            'cell_style': table_cell_bold_style,
        },
        {
            'titulo': 'Producto',
            'valor': lambda p: escape(p.nombre or ''),
            'peso': 115,
            'header_style': table_header_style,
            'cell_style': table_cell_style,
        },
        {
            'titulo': 'Características',
            'valor': lambda p: _format_rich_text(p.caracteristicas),
            'peso': 248,
            'header_style': table_header_style,
            'cell_style': table_cell_style,
        },
        {
            'titulo': 'Precios',
            'valor': lambda p: _format_precios(p.precios),
            'peso': 115,
            'header_style': table_header_style,
            'cell_style': table_cell_style,
        },
        {
            'titulo': 'Cantidad',
            'valor': lambda p: f'{p.cantidad:,}',
            'peso': 60,
            'header_style': table_header_right_style,
            'cell_style': table_cell_right_style,
        },
    ]

    pesos = [col.get('peso', PESO_POR_DEFECTO) for col in columnas]
    total_pesos = sum(pesos)
    col_widths = [ancho_util * p / total_pesos for p in pesos]

    # Encabezados generados desde la misma lista de columnas
    data = [[Paragraph(str(col['titulo']), col['header_style']) for col in columnas]]

    # Ordenar por empresa y código para mantener el reporte organizado
    productos_ordenados = sorted(productos, key=lambda p: (p.empresa_nombre.lower(), p.codigo.lower()))

    for p in productos_ordenados:
        fila = [Paragraph(str(col['valor'](p)), col['cell_style']) for col in columnas]
        data.append(fila)

    table_kwargs = {'colWidths': col_widths, 'repeatRows': 1, 'hAlign': 'LEFT'}
    if 'splitInRow' in inspect.signature(Table.__init__).parameters:
        table_kwargs['splitInRow'] = 1

    table = Table(data, **table_kwargs)
    table.setStyle(
        TableStyle(
            [
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4f46e5')),
                ('VALIGN', (0, 0), (-1, 0), 'MIDDLE'),
                ('TOPPADDING', (0, 0), (-1, 0), 8),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
                ('LEFTPADDING', (0, 0), (-1, -1), 6),
                ('RIGHTPADDING', (0, 0), (-1, -1), 6),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
                ('BOX', (0, 0), (-1, -1), 0.75, colors.HexColor('#94a3b8')),
                ('VALIGN', (0, 1), (-1, -1), 'TOP'),
                ('TOPPADDING', (0, 1), (-1, -1), 7),
                ('BOTTOMPADDING', (0, 1), (-1, -1), 7),
            ]
        )
    )

    story.append(table)
    doc.build(story, canvasmaker=NumberedCanvas)
    buffer.seek(0)
    return buffer


# ==========================================
# BLOCKCHAIN AUDIT LEDGER LOGIC
# ==========================================
blockchain: List[Block] = []


def calculate_hash(index: int, timestamp: float, action: str, details: str, previous_hash: str) -> str:
    value = f'{index}{timestamp}{action}{details}{previous_hash}'
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def init_blockchain():
    if not blockchain:
        genesis_timestamp = time.time()
        genesis_hash = calculate_hash(
            0, genesis_timestamp, 'GENESIS', 'Creación de la cadena de auditoría criptográfica', '0'
        )
        blockchain.append(
            Block(
                index=0,
                timestamp=genesis_timestamp,
                action='GENESIS',
                details='Creación de la cadena de auditoría criptográfica',
                previous_hash='0',
                hash=genesis_hash,
            )
        )


# Inicializar al importar
init_blockchain()


# ==========================================
# ENDPOINTS API
# ==========================================


@app.get('/health')
def health_check():
    return {'status': 'healthy'}


@app.get('/')
def read_root():
    return {'name': 'FastAPI Microservice', 'status': 'Running'}


# Generar Reporte PDF
@app.post('/api/micro/pdf/generate')
def generate_pdf(productos: List[ProductoDTO], sesion: Sesion):
    try:
        buffer = build_pdf_buffer(productos)
        return StreamingResponse(
            buffer,
            media_type='application/pdf',
            headers={'Content-Disposition': 'attachment; filename=reporte_inventario.pdf'},
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f'Error generando PDF: {str(e)}')


# Enviar Reporte PDF por correo real a CUALQUIER destinatario vía Brevo API (Puerto 443)
@app.post('/api/micro/email/send-pdf')
def send_pdf(dto: EmailSendDTO, request: Request, sesion: Sesion):
    restantes = consumir_uso('correo', request, sesion)
    try:
        # 1. Generar el buffer del PDF a partir de los datos
        buffer = build_pdf_buffer(dto.productos)
        pdf_bytes = buffer.getvalue()

        # 2. Leer la API Key de Brevo desde las variables de entorno
        brevo_api_key = os.getenv('BREVO_API_KEY')

        if brevo_api_key:
            # Convertir los bytes del PDF a cadena Base64
            pdf_base64 = base64.b64encode(pdf_bytes).decode('utf-8')

            # Endpoint oficial de Brevo REST API v3
            url = 'https://api.brevo.com/v3/smtp/email'

            headers = {
                'api-key': brevo_api_key,
                'Content-Type': 'application/json',
                'Accept': 'application/json',
            }

            payload = {
                'sender': {'name': 'DataSoft Inventory', 'email': 'ohdude040904@gmail.com'},
                'to': [{'email': dto.email}],
                'subject': 'Reporte de Inventario - DataSoft Inventory',
                'htmlContent': """
                    <h3>Hola,</h3>
                    <p>Adjunto encontrarás el reporte en formato PDF con la información consolidada de los productos por empresa.</p>
                    <br>
                    <p>Atentamente,<br><strong>DataSoft Inventory</strong></p>
                """,
                'attachment': [{'name': 'reporte_inventario.pdf', 'content': pdf_base64}],
            }

            response = requests.post(url, headers=headers, json=payload, timeout=15)

            if response.status_code in [200, 201]:
                return {
                    'status': 'success',
                    'message': f'Reporte enviado exitosamente al correo {dto.email}. Envíos restantes hoy: {restantes}.',
                }
            else:
                print(f'[BREVO ERROR] Status: {response.status_code} - Detail: {response.text}')
                raise HTTPException(status_code=500, detail=f'Error en la API de Brevo: {response.text}')

        else:
            raise HTTPException(status_code=500, detail='Falta configurar la variable BREVO_API_KEY en el entorno.')

    except Exception as e:
        print(f'[MAIL CRITICAL ERROR] Detalle del fallo: {str(e)}')
        raise HTTPException(status_code=500, detail=f'Error enviando correo: {str(e)}')


# Funcionalidad de Asistente de IA (Gemini)
@app.post('/api/micro/ai/suggest')
def ai_suggest_description(dto: AISuggestDTO, request: Request, sesion: Sesion):
    gemini_key = os.getenv('GEMINI_API_KEY')

    if not gemini_key:
        raise HTTPException(
            status_code=500,
            detail='Error de Configuración: La variable GEMINI_API_KEY no está definida en el archivo .env o no se leyó correctamente.',
        )

    restantes = consumir_uso('ia', request, sesion)

    # Se utiliza v1beta con la estructura oficial recomendada por Google
    url = 'https://generativelanguage.googleapis.com/v1/models/gemini-2.5-flash:generateContent'

    # Se pasa la API key como un parámetro Query limpio
    params = {'key': gemini_key}
    headers = {'Content-Type': 'application/json'}

    prompt = (
        f'Actúa como un experto en redacción de catálogos y marketing. '
        f'Optimiza la descripción del siguiente producto para el inventario de la empresa, '
        f'haciéndola más atractiva, descriptiva y profesional. '
        f"Nombre del Producto: '{dto.nombre}'. Características actuales: '{dto.caracteristicas}'. "
        f'Devuelve únicamente la descripción optimizada resultante, sin notas, saludos ni comentarios.'
    )

    payload = {'contents': [{'parts': [{'text': prompt}]}]}

    try:
        # Se agrega el argumento 'params=params' para que requests construya la URL de forma segura
        res = requests.post(url, json=payload, headers=headers, params=params, timeout=12)

        if res.status_code == 200:
            data = res.json()
            if 'candidates' in data and len(data['candidates']) > 0:
                suggested_text = data['candidates'][0]['content']['parts'][0]['text']
                return {'suggested': suggested_text.strip(), 'restantes': restantes}
            else:
                raise HTTPException(status_code=502, detail='Google AI respondió con una estructura inesperada.')
        else:
            print(f'[GEMINI ERROR DETECTED] Status: {res.status_code} - Body: {res.text}')
            raise HTTPException(status_code=res.status_code, detail=f'Google API devolvió un error: {res.text}')

    except requests.exceptions.RequestException as e:
        raise HTTPException(
            status_code=503,
            detail=f'Fallo de conexión con el servicio de Inteligencia Artificial: {str(e)}',
        )


# Libro Criptográfico de Auditoría (Blockchain)
@app.post('/api/micro/blockchain/add')
def add_transaction_block(dto: TransactionDTO, sesion: Sesion):
    try:
        previous_block = blockchain[-1]
        new_index = previous_block.index + 1
        current_timestamp = time.time()
        new_hash = calculate_hash(new_index, current_timestamp, dto.action, dto.details, previous_block.hash)
        new_block = Block(
            index=new_index,
            timestamp=current_timestamp,
            action=dto.action,
            details=dto.details,
            previous_hash=previous_block.hash,
            hash=new_hash,
        )
        blockchain.append(new_block)
        return new_block
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get('/api/micro/blockchain/ledger')
def get_blockchain_ledger(sesion: Sesion):
    # Validar integridad en tiempo real
    is_valid = True
    for i in range(1, len(blockchain)):
        current = blockchain[i]
        previous = blockchain[i - 1]

        # Calcular hash esperado
        recalculated_hash = calculate_hash(
            current.index, current.timestamp, current.action, current.details, current.previous_hash
        )
        if current.hash != recalculated_hash:
            is_valid = False
            break
        if current.previous_hash != previous.hash:
            is_valid = False
            break

    return {'chain': blockchain, 'is_valid': is_valid, 'length': len(blockchain)}
