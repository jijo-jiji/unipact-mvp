import axios from 'axios';
import { isNativeApp } from '../native/platform';
import { clearTokens, getTokens, loadSession, saveTokens } from '../native/session';

// 1. Define the Base URL (Where Django lives)
const getBaseUrl = () => {
  // Production builds: set VITE_API_BASE_URL, e.g. https://api.unipact.my/api
  if (import.meta.env.VITE_API_BASE_URL) {
    return import.meta.env.VITE_API_BASE_URL.replace(/\/$/, '');
  }

  // Development: talk to the local Django server on the same hostname the page was opened with,
  // so cookies are not treated as cross-site (localhost and 127.0.0.1 count as different sites)
  const hostname = window.location.hostname === '127.0.0.1' ? '127.0.0.1' : 'localhost';
  if (import.meta.env.PROD) {
    console.error('VITE_API_BASE_URL is not set; API calls will go to a local server and fail.');
  }
  return `http://${hostname}:8000/api`;
};

const BASE_URL = getBaseUrl();

// 2. Create the Axios Instance (The Communicator)
const api = axios.create({
  baseURL: BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  withCredentials: !isNativeApp, // the website uses HttpOnly cookies; the phone app uses tokens (below)
});

// Phone app: send the stored token, and keep whatever the API hands back (sign-in, refresh, sign-out)
if (isNativeApp) {
  api.interceptors.request.use(async (config) => {
    await loadSession();
    config.headers['X-UniPact-Client'] = 'native';
    const tokens = getTokens();
    if (tokens?.access && !config.headers.Authorization) config.headers.Authorization = `Bearer ${tokens.access}`;
    if (config.url?.includes('/users/token/refresh/') && tokens?.refresh) config.data = { refresh: tokens.refresh };
    return config;
  });
  const keepTokens = async (headers) => {
    if (!headers) return;
    if (headers['x-unipact-access']) await saveTokens(headers['x-unipact-access'], headers['x-unipact-refresh']);
    else if (headers['x-unipact-signed-out']) await clearTokens();
  };
  api.interceptors.response.use(
    async (response) => { await keepTokens(response.headers); return response; },
    async (error) => { await keepTokens(error.response?.headers); return Promise.reject(error); },
  );
}

// 3. Response Interceptor: access tokens expire after 60 minutes, so on a 401
// quietly swap the refresh cookie for a new access token and retry once.
const AUTH_PATHS = ['/users/login/', '/users/token/refresh/', '/users/logout/', '/users/password/forgot/', '/users/password/reset/', '/users/users/claim/', '/users/users/claim/preview/'];
let refreshPromise = null;

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    const isAuthCall = AUTH_PATHS.some((path) => original?.url?.includes(path));

    if (error.response?.status === 401 && original && !original._retried && !isAuthCall) {
      original._retried = true;
      delete original.headers?.Authorization; // re-sent with the new token on the retry
      try {
        refreshPromise = refreshPromise || api.post('/users/token/refresh/');
        await refreshPromise;
        return api(original);
      } catch {
        // Refresh failed: the session is really over, surface the original 401
      } finally {
        refreshPromise = null;
      }
    }
    return Promise.reject(error);
  }
);

export default api;
