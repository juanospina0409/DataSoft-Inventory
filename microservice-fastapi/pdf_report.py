"""Inventory report in PDF, built with ReportLab."""

import inspect
import io
import re
from datetime import datetime
from typing import Dict, List
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from schemas import ProductoDTO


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

    generated = datetime.now(ZoneInfo('America/Bogota'))
    story.append(Paragraph('Reporte General de Inventario', title_style))
    story.append(
        Paragraph(
            f'Fecha de generación: {generated:%Y-%m-%d %H:%M} (hora de Colombia) | Generado por: Sistema de Microservicios',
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
