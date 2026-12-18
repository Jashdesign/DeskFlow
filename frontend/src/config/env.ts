export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/+$/, '');

export const ROOT_DOMAIN = (import.meta.env.VITE_ROOT_DOMAIN ?? '')
  .trim()
  .toLowerCase()
  .replace(/^\.+|\.+$/g, '');
