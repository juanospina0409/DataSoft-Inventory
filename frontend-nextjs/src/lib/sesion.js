/** Indica si hay una sesión vigente. Si venció, la borra para que se vuelva a iniciar. */
export function haySesion() {
  if (!localStorage.getItem('token')) return false;

  let vence;
  try {
    vence = JSON.parse(localStorage.getItem('user')).vence;
  } catch {
    vence = null;
  }
  if (new Date(vence) > new Date()) return true;

  localStorage.removeItem('token');
  localStorage.removeItem('user');
  return false;
}
