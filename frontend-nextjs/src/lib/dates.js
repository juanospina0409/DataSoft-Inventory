export const formatDate = (date, dateStyle = 'long') =>
  new Date(date).toLocaleString('es-CO', { dateStyle, timeStyle: 'short' });
