/**
 * Конфигурация подключения к Backend API.
 * Если VITE_API_URL не задан, использует текущий хост браузера на порту 8000.
 */
const envApiUrl = import.meta.env.VITE_API_URL?.trim();

const defaultApiUrl =
  typeof window !== 'undefined'
    ? `${window.location.protocol}//${window.location.hostname}:8000`
    : 'http://localhost:8000';

export const API_BASE_URL: string =
  envApiUrl && envApiUrl.length > 0 ? envApiUrl : defaultApiUrl;
