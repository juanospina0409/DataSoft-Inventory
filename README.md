# DataSoft Inventory

> **Aplicación fullstack** de gestión de inventarios empresariales construida con **Django + FastAPI + Next.js + PostgreSQL**, siguiendo principios de Arquitectura Limpia y microservicios.

## 🎬 Video de Presentación

https://github.com/user-attachments/assets/b426c01e-78a2-4b4d-a322-0149bda94743

---

## Cuenta de Demostración

| Correo | Contraseña | Rol |
|---|---|---|
| `externo@datatest.com` | `password123` | Externo (solo lectura) |

Permite consultar empresas, productos e inventario, y probar la IA desde **IA & Auditoría**. Para probar el CRUD, regístrate como `Administrador`.

---

## Tabla de Contenidos

- [Arquitectura del Sistema](#arquitectura-del-sistema)
- [Stack Tecnológico](#stack-tecnológico)
- [Prerrequisitos](#prerrequisitos)
- [Instalación Rápida](#instalación-rápida)
- [Variables de Entorno](#variables-de-entorno)
- [Calidad de Código y Comprobaciones](#calidad-de-código-y-comprobaciones)
- [Ejecución de Servidores de Desarrollo](#ejecución-de-servidores-de-desarrollo)
- [Endpoints de la API](#endpoints-de-la-api)
- [Funcionalidades Principales](#funcionalidades-principales)
- [Licencia](#licencia)

---

## Arquitectura del Sistema

El proyecto sigue una **arquitectura de microservicios** con una capa de dominio desacoplada:

```
datasoft-inventory/
│
├── domain-package/          ← Capa de Dominio (Entidades Pydantic)
├── backend-django/          ← Backend principal (REST API + Auth)
├── microservice-fastapi/    ← Microservicio auxiliar (PDF, Brevo, Gemini, Auditoría)
├── frontend-nextjs/         ← Frontend (Next.js 16 - Pages Router)
├── docker-compose.yml       ← Orquestación de PostgreSQL + pgvector
├── pyproject.toml           ← Configuración global de Ruff (linter/formatter de Python)
└── .env                     ← Variables de entorno (local)
```

### Resumen por carpeta

| Carpeta | Responsabilidad |
|---|---|
| **`domain-package/`** | Paquete Python gestionado con **Poetry**. Contiene las entidades puras del negocio (`Empresa` y `Producto`) y sus reglas de validación, usando **Pydantic**. Django las aplica al crear y editar. Está **completamente desacoplada** de Django, HTTP, vistas o infraestructura. |
| **`backend-django/`** | API REST desarrollada con **Django 6 + Django REST Framework**. Gestiona autenticación con tokens, CRUD de empresas y productos, y persistencia en **PostgreSQL**. Consume `domain-package` a través del `sys.path`. |
| **`microservice-fastapi/`** | Microservicio independiente con **FastAPI**. Proporciona: generación de **reportes PDF** (ReportLab), envío de **emails con adjuntos** (Brevo REST API), sugerencias con **IA Generativa** (Gemini API), y la **verificación del libro de auditoría criptográfico** (Blockchain simplificada con SHA-256). |
| **`frontend-nextjs/`** | Interfaz de usuario con **Next.js 14 + React 18**. Incluye páginas para login, gestión de empresas, productos, vista de inventario con descarga/envío de PDF, y un copiloto de IA. Usa **Lucide React** para iconografía. |

---

## Stack Tecnológico

| Capa | Tecnología |
|---|---|
| Frontend | Next.js 14, React 18, Lucide React |
| Backend API | Django 6, Django REST Framework, Token Auth |
| Microservicio | FastAPI, Uvicorn, ReportLab, Gemini AI |
| Dominio | Python, Pydantic v2, Poetry |
| Base de Datos | PostgreSQL 16 + pgvector (Docker) |
| Infraestructura | Docker Compose |
| Email | Brevo REST API |
| IA Generativa | Google Gemini 2.5 Flash |
| Auditoría | Blockchain simplificada (SHA-256) |

---

## Prerrequisitos

- **Python 3.13+** → [python.org](https://www.python.org/downloads/)
- **Node.js 18+** y **npm** → [nodejs.org](https://nodejs.org/)
- **Docker Desktop** → [docker.com](https://www.docker.com/products/docker-desktop/)
- **Poetry** (para el paquete de dominio) → [python-poetry.org](https://python-poetry.org/docs/#installation)
- **Git** → [git-scm.com](https://git-scm.com/)

---

## Instalación Rápida

### 1. Clonar el repositorio y configurar el archivo de entorno

Copia el ejemplo de entorno y configura tus llaves (`BREVO_API_KEY` y `GEMINI_API_KEY`):

```bash
cp .env.example .env
```

### 2. Levantar la base de datos con Docker

```bash
docker compose up -d
```
> **Nota:** La base de datos se expone en el puerto **5432** del host (`5432:5432` en el contenedor) para evitar conflictos locales.

### 3. Configurar el Backend (Django)

```bash
cd backend-django

# Instalar dependencias
pip install -r requirements.in

# Aplicar migraciones
python3 manage.py migrate
python3 init_db.py          # Crea los usuarios iniciales de prueba
cd ..
```

```bash
# Opcional: instalar pip-tools para autogenerar requirements.txt con las dependencias y sus versiones
pip-compile requirements.in
```

### 4. Configurar el Microservicio (FastAPI)

```bash
cd microservice-fastapi
pip install -e ../domain-package -r requirements.in
cd ..
```

### 5. Configurar el Frontend (Next.js)

```bash
cd frontend-nextjs
npm install
cd ..
```

---

## Variables de Entorno

El proyecto utiliza un único archivo `.env` en la **raíz del proyecto** que es leído por los tres servicios (Django, FastAPI, y Docker Compose).

Consulta el archivo [`.env.example`](.env.example) como plantilla:

| Variable | Descripción | Valor de ejemplo |
|---|---|---|
| `DB_USER` | Usuario de PostgreSQL | `lite_user` |
| `DB_PASSWORD` | Contraseña de PostgreSQL | `lite_password` |
| `DB_NAME` | Nombre de la base de datos | `lite_db` |
| `DB_PORT` | Puerto de la base de datos (por defecto) | `5432` |
| `ADMIN_PASSWORD` | Contraseña inicial de `admin@datatest.com`. Sin ella, esa cuenta no puede entrar | *(elige una propia)* |
| `INTERNAL_API_KEY` | Clave compartida entre Django y FastAPI. Sin ella, la IA y el correo quedan desactivados | *(genera una propia)* |
| `BACKEND_URL` | URL de Django que usa FastAPI para validar sesiones | `http://127.0.0.1:8000` |
| `GEMINI_API_KEY` | API Key de Google Gemini (para IA) | `tu_api_key_aqui` |
| `BREVO_API_KEY` | API Key de Brevo (para envío de correos) | `tu_api_key_de_brevo` |
| `BREVO_SENDER_EMAIL` | Opcional: correo remitente, verificado en Brevo | `reportes@tu-dominio.com` |


### Variables de Entorno en Producción (Despliegue)

Cuando el proyecto se encuentra desplegado en producción, las variables se configuran en las plataformas de hosting en lugar de usar el archivo `.env` local:

* **En Render** (Backend Django y Microservicio FastAPI):
  * `BREVO_API_KEY`: API Key para el envío de correos desde brevo.com.
  * `GEMINI_API_KEY`: API Key para el copiloto de IA de Google Gemini.
  * Variables de la base de datos PostgreSQL de producción (`DB_USER`, `DB_PASSWORD`, `DB_NAME`, `DB_HOST`).
  * `DJANGO_SECRET_KEY`: Llave secreta para Django.
  * `INTERNAL_API_KEY`: La misma clave en los dos servicios.
  * `LIMITE_IA_EQUIPO`, `LIMITE_IA_IP`, `LIMITE_IA_TOTAL`, `LIMITE_CORREO_EQUIPO`, `LIMITE_CORREO_IP` y `LIMITE_CORREO_TOTAL` (opcionales, en Django): cambian los límites diarios.
  * `ADMIN_PASSWORD`: Contraseña inicial del administrador (solo en el backend Django).
  * `CORS_ORIGENES` (opcional, en los dos servicios): direcciones del frontend, separadas por comas. Necesaria si cambia el dominio.
  * `DIAS_SESION` (opcional, en Django): duración de la sesión.

* **En Vercel** (Frontend Next.js):
  * `NEXT_PUBLIC_API_URL`: URL de la API del backend en Render (ej. `https://...onrender.com`).
  * `NEXT_PUBLIC_FASTAPI_URL`: URL de la API del microservicio en Render (ej. `https://...onrender.com`).

---

## Calidad de Código y Comprobaciones

El proyecto cuenta con herramientas estandarizadas de calidad de código:

- **Python (Django & FastAPI):** Utiliza **Ruff** para linting y formateo.
  ```bash
  python3 -m ruff check .
  python3 -m ruff format .
  ```
- **Frontend (Next.js):** Utiliza **ESLint** (Flat Config) y **Prettier**.
  ```bash
  cd frontend-nextjs
  npm run lint
  npm run format
  ```
- **Pruebas de Django** (necesitan PostgreSQL en ejecución; usan una base de datos temporal):
  ```bash
  cd backend-django
  python3 manage.py test
  ```
  Cubren autenticación, usuarios de demostración, permisos por rol, validación de dominio y CRUD de empresas y productos.
- **Pruebas de FastAPI** (Brevo y Gemini se simulan: no envían correos ni consumen cuota):
  ```bash
  cd microservice-fastapi
  pip install -e ../domain-package pytest httpx
  python3 -m pytest
  ```
  Cubren generación de PDF, envío de correo, sugerencia de IA y libro de auditoría.

### Registros (logs)

Django y FastAPI escriben cada evento en la consola como una línea JSON. Los errores 500 de Django incluyen su causa en `exception`. El campo `request_id` es el mismo valor del encabezado `X-Request-ID` de la respuesta, y FastAPI se lo envía a Django: sirve para seguir una petición en los dos servicios.

### Integración continua (CI)

GitHub Actions ejecuta [`ci.yml`](.github/workflows/ci.yml) en cada PR, en cada push a `main` y todos los lunes. Comprueba el estilo, las migraciones, las pruebas, el build del frontend, y que las tres imágenes Docker se construyan y arranquen.

---

## Ejecución de Servidores de Desarrollo

### Opción 1: Levantar todos los servicios con Docker (Recomendado)

Desde la raíz del proyecto, con un único comando se levantan PostgreSQL (`5432`), Django (`8000`), FastAPI (`8001`) y Next.js (`3000`) con recarga automática:

```bash
docker compose up
```

> Si cambias dependencias (`requirements.in` o `package.json`), reconstruye las imágenes con `docker compose up --build`. Para detener todo: `docker compose down`.

### Opción 2: Iniciar los 4 procesos en terminales separadas

1. **Base de Datos:** (Puerto 5432)
```bash
docker compose up -d db
```

2. **Django:** (Puerto 8000)
```bash
cd backend-django
python3 manage.py runserver
```

3. **FastAPI:** (Puerto 8001)

```bash
cd microservice-fastapi
uvicorn main:app --port 8001 --reload
```
> Documentación interactiva (Swagger): **http://127.0.0.1:8001/docs**

4. **Next.js:** (Puerto 3000)
```bash
cd frontend-nextjs
npm run dev
```

## Endpoints de la API

### Backend Django (`http://127.0.0.1:8000/api/`)

| Método | Endpoint | Descripción |
|---|---|---|
| `POST` | `/api/auth/register/` | Registrar un nuevo usuario |
| `POST` | `/api/auth/login/` | Iniciar sesión (devuelve token) |
| `GET` | `/api/auth/me/` | Obtener perfil del usuario autenticado |
| `GET/POST` | `/api/empresas/` | Listar / Crear empresas |
| `GET/PUT/DELETE` | `/api/empresas/{nit}/` | Detalle / Editar / Eliminar empresa |
| `GET/POST` | `/api/productos/` | Listar / Crear productos |
| `GET/PUT/DELETE` | `/api/productos/{id}/` | Detalle / Editar / Eliminar producto |
| `POST` | `/api/copias/diaria/` | Crear la copia de hoy, si no existe |
| `GET` | `/api/auditoria/` | Cadena de auditoría completa |
| `GET` | `/api/copias/` | Listar copias (cuenta principal) |
| `POST` | `/api/copias/{id}/restaurar/` | Restaurar una copia (cuenta principal) |

### Microservicio FastAPI (`http://127.0.0.1:8001`)

Salvo `/` y `/health`, todos exigen el encabezado `Authorization: Token <token>` que devuelve el login de Django.

| Límite diario | Por equipo | Por IP | Total de la aplicación |
|---|---|---|---|
| Sugerencias de IA | 4 | 8 | 15 |
| Correos | 4 | 8 | 30 |

Se renuevan a medianoche del Pacífico (2 o 3 a. m. en Colombia), igual que la cuota de Gemini.

| Método | Endpoint | Descripción |
|---|---|---|
| `GET` | `/` | Health check del microservicio |
| `POST` | `/api/micro/pdf/generate` | Generar reporte PDF del inventario |
| `POST` | `/api/micro/email/send-pdf` | Enviar reporte PDF por correo electrónico |
| `POST` | `/api/micro/ai/suggest` | Sugerencia de descripción con IA (Gemini) |
| `GET` | `/api/micro/blockchain/ledger` | Verificar la cadena de auditoría y ver los últimos 50 bloques |

---

## Funcionalidades Principales

- **CRUD de Empresas y Productos** con control de acceso por roles.
- **Autenticación con tokens** que vencen a los 7 días, contraseñas encriptadas y límite de intentos por IP.
- **Copias de seguridad diarias** de empresas y productos. Se conservan las últimas 14, y la cuenta principal las restaura desde la página **Copias**.
- **Roles de usuario**, disponibles en el registro público:
  - `Externo`: solo lectura.
  - `Administrador`: crea empresas y productos, y edita o elimina **solo los que creó**, marcados como "Creado por ti".
- **Cuenta principal** (`admin@datatest.com`): gestiona todos los datos. No se puede obtener desde el registro.
- **Generación de reportes PDF** con ReportLab desde el microservicio.
- **Envío de reportes por email** a cualquier destinatario vía la API REST de Brevo.
- **Copiloto de IA** que sugiere descripciones de productos usando Google Gemini.
- **Libro de auditoría criptográfico (Blockchain)**: Django registra cada cambio en la base de datos y FastAPI verifica la cadena.
- **Capa de dominio independiente** gestionada con Poetry, siguiendo Clean Architecture.
- **PostgreSQL con pgvector** preparado para búsquedas semánticas con embeddings.

---

## Licencia

Proyecto desarrollado para **DataSoft Inventory — 2026**.
