import base64
import json
import os
import re
import subprocess
import sys
from types import SimpleNamespace

import pytest
import requests
from domain.auditoria import SEAL_ALERT, calcular_hash
from fastapi.testclient import TestClient
from main import app
from pdf_report import _format_precios, _format_rich_text, build_pdf_buffer
from request_logging import configure_logging
from seguridad import django_http

client = TestClient(app, headers={'Authorization': 'Token sesion-valida', 'X-Equipo': 'equipo-1'})
anonimo = TestClient(app)


def answer(status_code, body=None, **extra):
    """Response of another service. A text body is one that is not JSON."""
    is_text = isinstance(body, str)

    def read():
        return json.loads(body) if is_text else body

    return SimpleNamespace(status_code=status_code, text=body if is_text else json.dumps(body), json=read, **extra)


SUGGESTION = {'nombre': 'Portátil', 'caracteristicas': '16GB'}


def suggest(monkeypatch, gemini_response, **request):
    monkeypatch.setenv('GEMINI_API_KEY', 'clave-de-prueba')
    monkeypatch.setattr(requests, 'post', lambda url, **kwargs: gemini_response)
    return client.post('/api/micro/ai/suggest', json=SUGGESTION, **request)


def product(**changes):
    return {
        'id': 1,
        'codigo': 'P-1',
        'nombre': 'Portátil',
        'caracteristicas': '16GB RAM',
        'precios': {'USD': 350.0},
        'cantidad': 5,
        'empresa': '900-1',
        'empresa_detalle': {'nit': '900-1', 'nombre': 'Datasoft'},
        **changes,
    }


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
    estado = SimpleNamespace(
        usos=[],
        request_ids=[],
        respuesta_uso=(200, {'restantes': 3}),
        bloques=crear_cadena(3),
        audit_headers={'X-Audit-Seal': 'valid'},
        products=(200, [product()]),
        is_main_account=False,
    )

    def request_falso(metodo, url, headers, **opciones):
        estado.request_ids.append(headers['X-Request-ID'])
        if headers['Authorization'] != 'Token sesion-valida':
            return answer(401, {'detail': 'Tu sesión venció.', 'code': 'authentication_failed'})
        if url.endswith('/api/auth/me/'):
            return answer(200, {'es_principal': estado.is_main_account})
        if url.endswith('/api/auditoria/'):
            return answer(200, estado.bloques, headers=estado.audit_headers)
        if url.endswith('/api/productos/'):
            return answer(*estado.products)
        estado.usos.append((url.split('/api/')[1], headers['X-Clave-Interna'], opciones['json']))
        return answer(*estado.respuesta_uso)

    monkeypatch.setenv('INTERNAL_API_KEY', 'clave-interna')
    monkeypatch.setattr(django_http, 'request', request_falso)
    return estado


@pytest.fixture
def reported(monkeypatch):
    """Records the products that reach the PDF, which is compressed and cannot be searched."""
    calls = []

    def build(products):
        calls.append(products)
        return build_pdf_buffer(products)

    monkeypatch.setattr('main.build_pdf_buffer', build)
    return calls


@pytest.fixture
def brevo(monkeypatch):
    """Simulates Brevo: the tests never send a real email."""
    state = SimpleNamespace(sent=[], response=answer(201, {}))

    def fake_post(url, **kwargs):
        state.sent.append((url, kwargs['json']))
        return state.response

    monkeypatch.setenv('BREVO_API_KEY', 'clave-de-prueba')
    monkeypatch.setattr(requests, 'post', fake_post)
    return state


def test_does_not_start_without_the_django_url():
    # Empty instead of missing, so that a local .env file does not fill it in
    environment = {**os.environ, 'BACKEND_URL': ''}
    process = subprocess.run([sys.executable, '-c', 'import main'], env=environment, capture_output=True, text=True)
    assert process.returncode != 0
    assert 'BACKEND_URL is not set' in process.stderr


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


def test_pdf_with_long_markdown_and_special_chars(django):
    long_text = '**Potencia Extrema**\n* **Procesador:** AMD Ryzen AI 7.\n* **GPU:** RTX 5070 12GB GDDR7.'
    django.products = (200, [product(nombre='Celular & Tablet <Lite>'), product(caracteristicas=long_text)])
    response = client.post('/api/micro/pdf/generate', json={})
    assert response.status_code == 200
    assert response.headers['content-type'] == 'application/pdf'
    assert response.content.startswith(b'%PDF-')


def test_pdf_of_an_empty_inventory(django):
    django.products = (200, [])
    response = client.post('/api/micro/pdf/generate', json={})
    assert response.status_code == 200
    assert response.content.startswith(b'%PDF-')


def test_an_invalid_price_does_not_break_the_report(django, reported):
    django.products = (200, [product(precios={'USD': None, 'COP': 5}), product(precios='texto')])
    assert client.post('/api/micro/pdf/generate', json={}).status_code == 200
    assert [p.precios for p in reported[0]] == [{'COP': 5}, {}]


FORGED = [{**product(nombre='CONTENIDO INVENTADO'), 'empresa_nombre': 'Falsa'}]


# The previous version of the frontend sends the products: they are accepted, but ignored
@pytest.mark.parametrize(
    'path, body',
    [
        ('/api/micro/pdf/generate', FORGED),
        ('/api/micro/email/send-pdf', {'email': 'a@example.com', 'productos': FORGED}),
    ],
)
def test_the_report_ignores_the_products_sent_by_the_browser(path, body, reported, brevo):
    assert client.post(path, json=body).status_code == 200
    assert [(p.nombre, p.empresa_nombre) for p in reported[0]] == [('Portátil', 'Datasoft')]


def test_reports_when_django_cannot_list_the_products(django):
    django.products = (500, None)
    response = client.post('/api/micro/pdf/generate', json={})
    assert response.status_code == 503
    assert response.json()['detail'] == 'Django respondió con el error 500.'


def test_verifica_la_cadena_que_escribe_django(django):
    data = client.get('/api/micro/blockchain/ledger').json()
    assert (data['is_valid'], data['length'], data['chain']) == (True, 3, django.bloques)

    django.bloques[1]['details'] = 'alterado'
    assert client.get('/api/micro/blockchain/ledger').json()['is_valid'] is False


def test_a_valid_chain_with_an_invalid_seal_is_not_valid(django):
    django.audit_headers = {'X-Audit-Seal': 'invalid'}
    assert client.get('/api/micro/blockchain/ledger').json()['is_valid'] is False


def test_without_a_seal_the_chain_is_reported_as_unverified(django):
    django.audit_headers = {}
    assert client.get('/api/micro/blockchain/ledger').status_code == 503


def test_counts_the_alerts_of_the_whole_chain(django):
    assert client.get('/api/micro/blockchain/ledger').json()['alerts'] == 0
    django.bloques[1]['action'] = SEAL_ALERT
    assert client.get('/api/micro/blockchain/ledger').json()['alerts'] == 1


def test_muestra_los_bloques_recientes_pero_verifica_todos(django):
    django.bloques = crear_cadena(60)
    data = client.get('/api/micro/blockchain/ledger').json()
    assert (len(data['chain']), data['chain'][-1]['index'], data['length'], data['is_valid']) == (50, 59, 60, True)

    django.bloques[2]['details'] = 'alterado'  # Fuera de los 50 visibles
    assert client.get('/api/micro/blockchain/ledger').json()['is_valid'] is False


def test_email_attaches_the_pdf(brevo, monkeypatch):
    response = client.post('/api/micro/email/send-pdf', json={'email': 'a@example.com'})
    assert response.status_code == 200
    assert 'a@example.com. Envíos restantes hoy: 3' in response.json()['message']
    url, email = brevo.sent[0]
    assert url.startswith('https://api.brevo.com/')
    assert email['to'] == [{'email': 'a@example.com'}]
    assert base64.b64decode(email['attachment'][0]['content']).startswith(b'%PDF-')

    monkeypatch.setenv('BREVO_SENDER_EMAIL', 'reportes@example.com')
    client.post('/api/micro/email/send-pdf', json={'email': 'a@example.com'})
    assert brevo.sent[1][1]['sender']['email'] == 'reportes@example.com'


def test_an_invalid_recipient_does_not_use_up_an_attempt(django, brevo):
    assert client.post('/api/micro/email/send-pdf', json={'email': 'no es un correo'}).status_code == 422
    assert (django.usos, brevo.sent) == ([], [])


def test_a_failure_of_our_own_does_not_use_up_an_attempt(django, brevo):
    django.products = (500, None)
    assert client.post('/api/micro/email/send-pdf', json={'email': 'a@example.com'}).status_code == 503
    assert (django.usos, brevo.sent) == ([], [])


def test_only_the_main_account_sees_what_brevo_answered(brevo, django):
    # Brevo includes the address of the server in this one
    brevo.response = answer(401, {'code': 'unauthorized', 'message': 'unrecognised IP address 1.2.3.4'})
    body = {'email': 'a@example.com'}
    response = client.post('/api/micro/email/send-pdf', json=body, headers={'X-Request-ID': 'abc-123'})
    visible = {
        'detail': 'Brevo respondió con el error 401 unauthorized.',
        'code': 'service_rejected',
        'request_id': 'abc-123',
    }
    assert (response.status_code, response.json()) == (502, visible)

    django.is_main_account = True
    response = client.post('/api/micro/email/send-pdf', json=body, headers={'X-Request-ID': 'abc-123'})
    assert response.json() == {**visible, 'cause': 'unrecognised IP address 1.2.3.4'}


def test_unexpected_errors_are_logged_and_readable_by_the_browser(monkeypatch, capsys):
    def fail(products):
        raise RuntimeError('detalle interno')

    monkeypatch.setattr('main.build_pdf_buffer', fail)
    configure_logging()
    origin = 'https://datasoft-inventory.vercel.app'
    response = client.post('/api/micro/pdf/generate', json={}, headers={'Origin': origin, 'X-Request-ID': 'abc-123'})
    event = json.loads(capsys.readouterr().err)
    assert (response.status_code, response.headers['access-control-allow-origin']) == (500, origin)
    assert response.json() == {
        'detail': 'Error inesperado en FastAPI (RuntimeError).',
        'code': 'unexpected_error',
        'request_id': 'abc-123',
    }
    assert event['request_id'] == 'abc-123'
    assert event['message'].startswith('POST /api/micro/pdf/generate: unexpected_error: ')
    assert 'RuntimeError: detalle interno' in event['exception']


def test_ia_devuelve_la_sugerencia(monkeypatch):
    # Se simula Gemini: la prueba no consume cuota
    respuesta = {'candidates': [{'content': {'parts': [{'text': ' Descripción mejorada \n'}]}}]}
    response = suggest(monkeypatch, answer(200, respuesta))
    assert response.status_code == 200
    assert response.json() == {'suggested': 'Descripción mejorada', 'restantes': 3}


def test_asks_gemini_for_plain_text(monkeypatch):
    prompts = []

    def fake_post(url, **kwargs):
        prompts.append(kwargs['json']['contents'][0]['parts'][0]['text'])
        return answer(500, '')

    monkeypatch.setenv('GEMINI_API_KEY', 'clave-de-prueba')
    monkeypatch.setattr(requests, 'post', fake_post)
    client.post('/api/micro/ai/suggest', json={'nombre': 'Portátil', 'caracteristicas': '16GB'})
    assert 'sin formato Markdown' in prompts[0]


def test_the_gemini_model_can_be_changed(monkeypatch):
    urls = []

    def fake_post(url, **kwargs):
        urls.append(url)
        return answer(500, '')

    monkeypatch.setenv('GEMINI_API_KEY', 'clave-de-prueba')
    monkeypatch.setattr(requests, 'post', fake_post)
    for model in ('', 'otro-modelo'):
        monkeypatch.setenv('GEMINI_MODEL', model)
        client.post('/api/micro/ai/suggest', json={'nombre': 'Portátil', 'caracteristicas': '16GB'})
    assert [url.split('/models/')[1] for url in urls] == [
        'gemini-3.5-flash-lite:generateContent',
        'otro-modelo:generateContent',
    ]


@pytest.mark.parametrize(
    'setting, path, body',
    [
        ('GEMINI_API_KEY', '/api/micro/ai/suggest', {'nombre': 'Portátil', 'caracteristicas': '16GB'}),
        ('BREVO_API_KEY', '/api/micro/email/send-pdf', {'email': 'a@example.com'}),
    ],
)
def test_without_its_key_a_service_is_unavailable(setting, path, body, django, monkeypatch):
    monkeypatch.delenv(setting, raising=False)
    response = client.post(path, json=body)
    assert (response.status_code, response.json()['code']) == (503, 'missing_setting')
    assert setting not in response.text
    assert django.usos == []

    django.is_main_account = True
    assert client.post(path, json=body).json()['cause'] == f'{setting} is not set'


RETIRED_MODEL = {'error': {'code': 404, 'message': 'This model is no longer available', 'status': 'NOT_FOUND'}}


@pytest.mark.parametrize(
    'gemini_response, detail, cause',
    [
        (
            answer(404, RETIRED_MODEL),
            'Google Gemini respondió con el error 404 NOT_FOUND.',
            'This model is no longer available',
        ),
        # A proxy in between can answer with something that is not JSON
        (answer(502, '<html>'), 'Google Gemini respondió con el error 502.', '<html>'),
        (
            answer(200, {'promptFeedback': {'blockReason': 'SAFETY'}}),
            'Google Gemini no devolvió texto (motivo: SAFETY).',
            'blockReason',
        ),
        (
            answer(200, {'candidates': [{'finishReason': 'MAX_TOKENS'}]}),
            'Google Gemini no devolvió texto (motivo: MAX_TOKENS).',
            'MAX_TOKENS',
        ),
        (answer(200, {'candidates': []}), 'Google Gemini no devolvió texto (motivo: respuesta vacía).', 'candidates'),
    ],
)
def test_a_gemini_failure_says_which_one_it_was(gemini_response, detail, cause, django, monkeypatch, capsys):
    configure_logging()  # To write where capsys can read it
    response = suggest(monkeypatch, gemini_response)
    assert (response.status_code, response.json()['detail']) == (502, detail)
    assert 'cause' not in response.json()
    assert cause in json.loads(capsys.readouterr().err)['message']

    django.is_main_account = True
    assert cause in suggest(monkeypatch, gemini_response).json()['cause']


def test_the_cause_never_includes_a_key(django, monkeypatch, capsys):
    configure_logging()
    django.is_main_account = True
    response = suggest(monkeypatch, answer(400, {'error': {'message': 'Invalid key: clave-de-prueba'}}))
    assert response.json()['cause'] == 'Invalid key: ***'
    assert 'clave-de-prueba' not in capsys.readouterr().err


def test_invalid_data_says_which_field(django):
    response = client.post('/api/micro/email/send-pdf', json={'email': 'no es un correo'})
    assert (response.status_code, response.json()['detail']) == (422, 'Datos no válidos: email.')


def test_the_errors_of_django_arrive_complete(django):
    django.products = (
        500,
        {'detail': 'Error inesperado en Django (OperationalError).', 'code': 'x', 'cause': 'timeout'},
    )
    django.is_main_account = True
    data = client.post('/api/micro/pdf/generate', json={}).json()
    assert (data['detail'], data['code'], data['cause']) == (*django.products[1].values(),)

    django.products = (502, '<html>Bad Gateway</html>')
    assert client.post('/api/micro/pdf/generate', json={}).json()['detail'] == 'Django respondió con el error 502.'


def test_a_connection_failure_does_not_reveal_the_gemini_key(monkeypatch, capsys):
    real_post = requests.post
    sent_headers = []

    def post_to_a_closed_port(url, **kwargs):
        sent_headers.append(kwargs['headers'])
        # requests includes the full URL in the error message
        return real_post(url.replace('https://generativelanguage.googleapis.com', 'http://127.0.0.1:9'), **kwargs)

    monkeypatch.setenv('GEMINI_API_KEY', 'secret-key')
    monkeypatch.setenv('NO_PROXY', '127.0.0.1')
    monkeypatch.setattr(requests, 'post', post_to_a_closed_port)
    configure_logging()  # So that it writes to the console captured by the test
    response = client.post('/api/micro/ai/suggest', json={'nombre': 'Portátil', 'caracteristicas': '16GB'})
    logged = capsys.readouterr().err

    assert response.status_code == 503
    assert sent_headers[0]['x-goog-api-key'] == 'secret-key'
    assert response.json()['detail'] == 'Google Gemini no respondió (ConnectionError).'
    assert '127.0.0.1' not in response.text  # Internal details are not revealed either
    assert '127.0.0.1' in logged
    assert 'secret-key' not in response.text + logged


def test_django_receives_the_same_request_id(django):
    response = client.get('/api/micro/blockchain/ledger', headers={'X-Request-ID': 'abc-123'})
    assert response.headers['x-request-id'] == 'abc-123'
    # Only one call: Django already checks the session when it lists the chain
    assert django.request_ids == ['abc-123']

    response = client.get('/api/micro/blockchain/ledger', headers={'X-Request-ID': 'not valid'})
    assert re.fullmatch('[0-9a-f]{32}', response.headers['x-request-id'])


RUTAS_PROTEGIDAS = [
    ('POST', '/api/micro/pdf/generate', {}),
    ('POST', '/api/micro/email/send-pdf', {'email': 'a@example.com'}),
    ('POST', '/api/micro/ai/suggest', {'nombre': 'Portátil', 'caracteristicas': '16GB'}),
    ('GET', '/api/micro/blockchain/ledger', None),
]


@pytest.mark.parametrize('metodo, ruta, datos', RUTAS_PROTEGIDAS)
def test_exige_una_sesion_valida(metodo, ruta, datos, django):
    assert anonimo.request(metodo, ruta, json=datos).status_code == 401
    response = anonimo.request(metodo, ruta, json=datos, headers={'Authorization': 'Token falso'})
    assert (response.status_code, response.json()['detail']) == (401, 'Tu sesión venció.')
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
    monkeypatch.setattr(requests, 'post', post_prohibido)
    django.respuesta_uso = (codigo_django, {'detail': 'Motivo que da Django', 'code': 'x'})
    for _, ruta, datos in RUTAS_PROTEGIDAS[1:3]:
        response = client.post(ruta, json=datos)
        assert (response.status_code, response.json()['detail']) == (esperado, 'Motivo que da Django')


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
        raise requests.exceptions.ConnectionError

    monkeypatch.setattr(django_http, 'request', sin_conexion)
    response = client.get('/api/micro/blockchain/ledger')
    assert (response.status_code, response.json()['detail']) == (503, 'Django no respondió (ConnectionError).')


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
