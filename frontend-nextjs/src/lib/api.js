import { clearCache } from './cache';
import { endSession, getToken } from './session';

const DJANGO_URL = process.env.NEXT_PUBLIC_API_URL;
const FASTAPI_URL = process.env.NEXT_PUBLIC_FASTAPI_URL;

const FIELD_LABELS = {
  caracteristicas: 'Características',
  codigo: 'Código',
  direccion: 'Dirección',
  nit: 'NIT',
  password: 'Contraseña',
  telefono: 'Teléfono',
};

/**
 * Failed request. Its message is written for the user. The rest helps to find the problem: `cause` only
 * comes for the main account, and `requestId` is the one in the logs of both services.
 */
export class ApiError extends Error {
  constructor(message, { status, code, cause, requestId } = {}) {
    super(message, { cause });
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

const labelOf = (field) =>
  FIELD_LABELS[field] ?? field.charAt(0).toUpperCase() + field.slice(1).replaceAll('_', ' ');

/** The servers answer with a general message (`detail` or `error`) or with a list per field. */
function readMessage(data) {
  if (typeof data?.detail === 'string') return data.detail;
  if (typeof data?.error === 'string') return data.error;
  if (!data || Array.isArray(data.detail)) return '';

  return Object.entries(data)
    .flatMap(([field, errors]) =>
      [errors]
        .flat()
        .filter((error) => typeof error === 'string')
        .map((error) => (field === 'non_field_errors' ? error : `${labelOf(field)}: ${error}`))
    )
    .join(' ');
}

async function send(service, url, { method = 'GET', body, headers } = {}) {
  const token = getToken();
  let response;
  try {
    response = await fetch(url, {
      method,
      headers: {
        ...(token && { Authorization: `Token ${token}` }),
        ...(body !== undefined && { 'Content-Type': 'application/json' }),
        ...headers,
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    console.error(error);
    const reason = navigator.onLine ? '' : ' Este equipo no tiene conexión a internet.';
    throw new ApiError(`No se pudo conectar con ${service}.${reason}`, { cause: error.message });
  }
  if (response.ok) return response;

  if (response.status === 401 && token) {
    endSession();
    window.location.assign('/login');
    throw new ApiError('Tu sesión venció. Vuelve a iniciar sesión.', { status: 401 });
  }
  const data = await response.json().catch(() => null);
  throw new ApiError(readMessage(data) || `${service} respondió con el error ${response.status}.`, {
    status: response.status,
    code: data?.code,
    cause: data?.cause,
    requestId: data?.request_id,
  });
}

/** Calls the Django API and returns its JSON. Throws an ApiError if it fails. */
export async function django(path, options) {
  try {
    const response = await send('Django', `${DJANGO_URL}${path}`, options);
    return response.status === 204 ? null : await response.json();
  } finally {
    // Any change can affect several lists: deleting a company also deletes its products. Even if it
    // fails, because the server may have saved it before the connection was lost
    if (options?.method && options.method !== 'GET') clearCache();
  }
}

// Identifies this browser to count the daily uses of the AI and the email. It can be
// deleted, which is why the server also counts by IP.
function deviceId() {
  let id = localStorage.getItem('equipo');
  if (!id) {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    id = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
    localStorage.setItem('equipo', id);
  }
  return id;
}

const sendToFastapi = (path, options) =>
  send('FastAPI', `${FASTAPI_URL}${path}`, { ...options, headers: { 'X-Equipo': deviceId() } });

/**
 * Render suspends FastAPI when nobody uses it, and starting it takes about 15 seconds. Calling it
 * when the app opens makes it ready by the time the user needs it. It does not use `/health` because
 * some ad blockers reject that address.
 */
export const wakeFastapi = () => fetch(`${FASTAPI_URL}/`).catch(() => {});

/** Calls the FastAPI microservice and returns its JSON. Throws an ApiError if it fails. */
export async function fastapi(path, options) {
  return (await sendToFastapi(path, options)).json();
}

export async function fastapiFile(path, options) {
  return (await sendToFastapi(path, options)).blob();
}
