import base64
from types import SimpleNamespace

import main
import pytest
from fastapi.testclient import TestClient
from main import _format_precios, _format_rich_text, app

client = TestClient(app)


def test_health_check():
    response = client.get('/health')
    assert response.status_code == 200
    data = response.json()
    assert 'status' in data
    assert data['status'] == 'healthy'


def test_get_ledger():
    response = client.get('/api/micro/blockchain/ledger')
    assert response.status_code == 200
    data = response.json()
    assert 'length' in data
    assert 'chain' in data
    assert data['is_valid'] is True


def test_format_rich_text_escapes_xml_and_converts_markdown():
    raw = '**Laptop Pro & Ultra**\n* **CPU:** > 5 GHz * **RAM:** 32 GB'
    formatted = _format_rich_text(raw)
    assert '<b>Laptop Pro &amp; Ultra</b>' in formatted
    assert '• <b>CPU:</b> &gt; 5 GHz' in formatted
    assert '<br/>• <b>RAM:</b> 32 GB' in formatted


def test_format_precios_multiline():
    formatted = _format_precios({'COP': 1234123.0, 'EUR': 123.5, 'USD': 345.0})
    assert formatted == '<b>COP:</b> $1,234,123<br/><b>EUR:</b> €123.50<br/><b>USD:</b> $345'


def test_generate_pdf_success_with_long_markdown_and_special_chars():
    payload = [
        {
            'codigo': 'P-TEST-001',
            'nombre': 'Celular & Tablet <Lite>',
            'caracteristicas': 'Pantalla OLED 6.5" con 8GB RAM.',
            'precios': {'COP': 1234123.0, 'EUR': 123.0, 'USD': 345.0},
            'cantidad': 40,
            'empresa_nombre': 'Lite',
        },
        {
            'codigo': 'P-TEST-002',
            'nombre': 'Lenovo Legion 5a Gen 11',
            'caracteristicas': (
                '**Potencia Extrema**\n* **Procesador:** AMD Ryzen AI 7.\n* **GPU:** RTX 5070 12GB GDDR7.'
            ),
            'precios': {'COP': 4111.0, 'EUR': 4111.0, 'USD': 1230000.0},
            'cantidad': 26,
            'empresa_nombre': 'Datasoft',
        },
    ]
    response = client.post('/api/micro/pdf/generate', json=payload)
    assert response.status_code == 200
    assert response.headers['content-type'] == 'application/pdf'
    assert response.content.startswith(b'%PDF-')


def test_generate_pdf_empty_list():
    response = client.post('/api/micro/pdf/generate', json=[])
    assert response.status_code == 200
    assert response.content.startswith(b'%PDF-')


@pytest.fixture
def cadena(monkeypatch):
    """Cadena de auditoría nueva, para no compartir bloques entre pruebas."""
    monkeypatch.setattr(main, 'blockchain', [])
    main.init_blockchain()
    return main.blockchain


def test_blockchain_enlaza_los_bloques(cadena):
    for accion in ('CREAR_EMPRESA', 'CREAR_PRODUCTO'):
        response = client.post('/api/micro/blockchain/add', json={'action': accion, 'details': 'detalle'})
        assert response.status_code == 200
    data = client.get('/api/micro/blockchain/ledger').json()
    assert data['is_valid'] is True
    assert [b['action'] for b in data['chain']] == ['GENESIS', 'CREAR_EMPRESA', 'CREAR_PRODUCTO']
    assert data['chain'][2]['previous_hash'] == data['chain'][1]['hash']


def test_blockchain_detecta_un_bloque_alterado(cadena):
    client.post('/api/micro/blockchain/add', json={'action': 'CREAR_EMPRESA', 'details': 'original'})
    cadena[1].details = 'alterado'
    assert client.get('/api/micro/blockchain/ledger').json()['is_valid'] is False


def test_email_adjunta_el_pdf(monkeypatch):
    # Se simula Brevo: la prueba nunca envía un correo real
    enviados = []

    def post_falso(url, **kwargs):
        enviados.append((url, kwargs['json']))
        return SimpleNamespace(status_code=201, text='')

    monkeypatch.setenv('BREVO_API_KEY', 'clave-de-prueba')
    monkeypatch.setattr(main.requests, 'post', post_falso)
    response = client.post('/api/micro/email/send-pdf', json={'email': 'a@example.com', 'productos': []})
    assert response.status_code == 200
    url, correo = enviados[0]
    assert url.startswith('https://api.brevo.com/')
    assert correo['to'] == [{'email': 'a@example.com'}]
    assert base64.b64decode(correo['attachment'][0]['content']).startswith(b'%PDF-')


def test_ia_devuelve_la_sugerencia(monkeypatch):
    # Se simula Gemini: la prueba no consume cuota
    respuesta = {'candidates': [{'content': {'parts': [{'text': ' Descripción mejorada \n'}]}}]}
    monkeypatch.setenv('GEMINI_API_KEY', 'clave-de-prueba')
    monkeypatch.setattr(
        main.requests, 'post', lambda url, **kwargs: SimpleNamespace(status_code=200, json=lambda: respuesta)
    )
    response = client.post('/api/micro/ai/suggest', json={'nombre': 'Portátil', 'caracteristicas': '16GB'})
    assert response.status_code == 200
    assert response.json() == {'suggested': 'Descripción mejorada'}


def test_ia_sin_clave_configurada(monkeypatch):
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    response = client.post('/api/micro/ai/suggest', json={'nombre': 'Portátil', 'caracteristicas': '16GB'})
    assert response.status_code == 500
    assert 'GEMINI_API_KEY' in response.json()['detail']
