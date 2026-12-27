import base64
import re
from types import SimpleNamespace

import main
import pytest
import seguridad
from domain.auditoria import calcular_hash
from fastapi.testclient import TestClient
from main import _format_precios, _format_rich_text, app
from request_logging import configure_logging

client = TestClient(app, headers={'Authorization': 'Token sesion-valida', 'X-Equipo': 'equipo-1'})
anonimo = TestClient(app)


def crear_cadena(largo):
    bloques, anterior = [], '0'
    for n in range(largo):
        datos = {'index': n, 'timestamp': 1.5 + n, 'action': f'ACCION_{n}', 'details': 'ñ', 'previous_hash': anterior}
        anterior = calcular_hash(**datos)
        bloques.append({**datos, 'hash': anterior})
    return bloques


@pytest.fixture(autouse=True)
def django(monkeypatch):
    """Simula a Django: acepta una sola sesión y guarda los usos que se le consultan."""
    estado = SimpleNamespace(usos=[], request_ids=[], respuesta_uso=(200, {'restantes': 3}), bloques=crear_cadena(3))

    def request_falso(metodo, url, headers, **opciones):
        estado.request_ids.append(headers['X-Request-ID'])
        if headers['Authorization'] != 'Token sesion-valida':
            return SimpleNamespace(status_code=401)
        if url.endswith('/api/auth/me/'):
            return SimpleNamespace(status_code=200)
        if url.endswith('/api/auditoria/'):
            return SimpleNamespace(status_code=200, json=lambda: estado.bloques)
        estado.usos.append((url.split('/api/')[1], headers['X-Clave-Interna'], opciones['json']))
        codigo, datos = estado.respuesta_uso
        return SimpleNamespace(status_code=codigo, json=lambda: datos)

    monkeypatch.setenv('INTERNAL_API_KEY', 'clave-interna')
    monkeypatch.setattr(seguridad.requests, 'request', request_falso)
    return estado


def test_health_check():
    response = client.get('/health')
    assert response.status_code == 200
    data = response.json()
    assert 'status' in data
    assert data['status'] == 'healthy'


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


def test_verifica_la_cadena_que_escribe_django(django):
    data = client.get('/api/micro/blockchain/ledger').json()
    assert (data['is_valid'], data['length'], data['chain']) == (True, 3, django.bloques)

    django.bloques[1]['details'] = 'alterado'
    assert client.get('/api/micro/blockchain/ledger').json()['is_valid'] is False


def test_muestra_los_bloques_recientes_pero_verifica_todos(django):
    django.bloques = crear_cadena(60)
    data = client.get('/api/micro/blockchain/ledger').json()
    assert (len(data['chain']), data['chain'][-1]['index'], data['length'], data['is_valid']) == (50, 59, 60, True)

    django.bloques[2]['details'] = 'alterado'  # Fuera de los 50 visibles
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
    assert response.json() == {'suggested': 'Descripción mejorada', 'restantes': 3}


def test_ia_sin_clave_configurada(monkeypatch):
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    response = client.post('/api/micro/ai/suggest', json={'nombre': 'Portátil', 'caracteristicas': '16GB'})
    assert response.status_code == 500
    assert 'GEMINI_API_KEY' in response.json()['detail']


def test_a_connection_failure_does_not_reveal_the_gemini_key(monkeypatch, capsys):
    real_post = main.requests.post
    sent_headers = []

    def post_to_a_closed_port(url, **kwargs):
        sent_headers.append(kwargs['headers'])
        # requests includes the full URL in the error message
        return real_post(url.replace('https://generativelanguage.googleapis.com', 'http://127.0.0.1:9'), **kwargs)

    monkeypatch.setenv('GEMINI_API_KEY', 'secret-key')
    monkeypatch.setenv('NO_PROXY', '127.0.0.1')
    monkeypatch.setattr(main.requests, 'post', post_to_a_closed_port)
    configure_logging()  # So that it writes to the console captured by the test
    response = client.post('/api/micro/ai/suggest', json={'nombre': 'Portátil', 'caracteristicas': '16GB'})
    logged = capsys.readouterr().err

    assert response.status_code == 503
    assert sent_headers[0]['x-goog-api-key'] == 'secret-key'
    assert '127.0.0.1' not in response.text  # Internal details are not revealed either
    assert 'Could not connect to Gemini' in logged
    assert 'secret-key' not in response.text + logged


def test_django_receives_the_same_request_id(django):
    response = client.get('/api/micro/blockchain/ledger', headers={'X-Request-ID': 'abc-123'})
    assert response.headers['x-request-id'] == 'abc-123'
    assert django.request_ids == ['abc-123', 'abc-123']

    response = client.get('/api/micro/blockchain/ledger', headers={'X-Request-ID': 'not valid'})
    assert re.fullmatch('[0-9a-f]{32}', response.headers['x-request-id'])


RUTAS_PROTEGIDAS = [
    ('POST', '/api/micro/pdf/generate', []),
    ('POST', '/api/micro/email/send-pdf', {'email': 'a@example.com', 'productos': []}),
    ('POST', '/api/micro/ai/suggest', {'nombre': 'Portátil', 'caracteristicas': '16GB'}),
    ('GET', '/api/micro/blockchain/ledger', None),
]


@pytest.mark.parametrize('metodo, ruta, datos', RUTAS_PROTEGIDAS)
def test_exige_una_sesion_valida(metodo, ruta, datos, django):
    assert anonimo.request(metodo, ruta, json=datos).status_code == 401
    assert anonimo.request(metodo, ruta, json=datos, headers={'Authorization': 'Token falso'}).status_code == 401
    assert django.usos == []


def test_solo_health_y_raiz_son_publicas():
    """Falla si se agrega una ruta nueva sin protegerla."""
    publicas = {'/', '/health', '/openapi.json', '/docs', '/docs/oauth2-redirect', '/redoc'}
    protegidas = {ruta for _, ruta, _ in RUTAS_PROTEGIDAS}
    assert {r.path for r in app.routes} == publicas | protegidas


@pytest.mark.parametrize('codigo_django, esperado', [(429, 429), (403, 503)])
def test_sin_usos_disponibles_no_llama_a_gemini_ni_a_brevo(codigo_django, esperado, django, monkeypatch):
    def post_prohibido(*args, **kwargs):
        raise AssertionError('No debió llamar al servicio externo')

    monkeypatch.setenv('GEMINI_API_KEY', 'clave-de-prueba')
    monkeypatch.setenv('BREVO_API_KEY', 'clave-de-prueba')
    monkeypatch.setattr(main.requests, 'post', post_prohibido)
    django.respuesta_uso = (codigo_django, {})
    for _, ruta, datos in RUTAS_PROTEGIDAS[1:3]:
        assert client.post(ruta, json=datos).status_code == esperado


def test_informa_a_django_el_equipo_y_la_ip_real(django, monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY', 'clave-de-prueba')
    django.respuesta_uso = (429, {})
    client.post(
        '/api/micro/ai/suggest',
        json={'nombre': 'Portátil', 'caracteristicas': ''},
        headers={'CF-Connecting-IP': '1.1.1.1', 'X-Forwarded-For': '9.9.9.9'},
    )
    assert django.usos == [('uso/ia/', 'clave-interna', {'equipo': 'equipo-1', 'ip': '1.1.1.1'})]


def test_si_django_no_responde_no_deja_pasar(monkeypatch):
    def sin_conexion(*args, **kwargs):
        raise seguridad.requests.exceptions.ConnectionError

    monkeypatch.setattr(seguridad.requests, 'request', sin_conexion)
    assert client.get('/api/micro/blockchain/ledger').status_code == 503


@pytest.mark.parametrize(
    'origen, permitido',
    [
        ('https://datasoft-inventory.vercel.app', True),
        ('https://datasoft-inventory-git-una-rama-dev-rok.vercel.app', True),
        ('https://otro.com', False),
        ('https://datasoft-inventory-x-dev-rok.vercel.app.otro.com', False),
    ],
)
def test_cors_solo_acepta_el_frontend(origen, permitido):
    response = anonimo.get('/health', headers={'Origin': origen})
    assert (response.headers.get('access-control-allow-origin') == origen) is permitido
