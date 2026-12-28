import { useState } from 'react';
import { clearCache } from './cache';

export const getToken = () => localStorage.getItem('token');

export function startSession(data) {
  localStorage.setItem('token', data.token);
  localStorage.setItem(
    'user',
    JSON.stringify({
      correo: data.correo,
      rol: data.rol,
      esPrincipal: data.es_principal,
      vence: data.vence,
    })
  );
}

export function endSession() {
  localStorage.removeItem('token');
  localStorage.removeItem('user');
  clearCache(); // The next user must not see what this one loaded
}

function readUser() {
  try {
    return JSON.parse(localStorage.getItem('user')) ?? {};
  } catch {
    // Unreadable, or rendering on the server, where there is no localStorage
    return {};
  }
}

/** Tells whether there is a current session. If it expired, removes it. */
export function hasSession() {
  if (getToken() && new Date(readUser().vence) > new Date()) return true;
  endSession();
  return false;
}

/** Logged-in user. It only decides what to show: the server checks every permission. */
export function useUser() {
  const [user] = useState(readUser);
  return { ...user, isAdmin: user.rol === 'Administrador' };
}
