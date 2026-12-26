const FASTAPI_URL = process.env.NEXT_PUBLIC_FASTAPI_URL;

// Identifica este navegador para contar los usos diarios de la IA y del correo.
// No es infalible (se puede borrar), por eso el servidor también cuenta por IP.
function idDeEquipo() {
  let id = localStorage.getItem('equipo');
  if (!id) {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    id = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
    localStorage.setItem('equipo', id);
  }
  return id;
}

/** Llama al microservicio FastAPI con la sesión del usuario. Con `datos` hace un POST. */
export function llamarMicroservicio(ruta, datos) {
  const headers = {
    Authorization: `Token ${localStorage.getItem('token')}`,
    'X-Equipo': idDeEquipo(),
  };
  if (datos === undefined) return fetch(`${FASTAPI_URL}${ruta}`, { headers });

  return fetch(`${FASTAPI_URL}${ruta}`, {
    method: 'POST',
    headers: { ...headers, 'Content-Type': 'application/json' },
    body: JSON.stringify(datos),
  });
}

/** Mensaje que envió el microservicio (límite alcanzado, sesión vencida...) o el indicado. */
export async function mensajeDeError(res, porDefecto) {
  const datos = await res.json().catch(() => ({}));
  return typeof datos.detail === 'string' ? datos.detail : porDefecto;
}
