import axios from 'axios';

import { API_BASE_URL } from '@/config/env';

import { toApiError } from './errors';
import { clearTokens, getAccessToken, getRefreshToken, notifySessionExpired, saveRefreshedTokens } from './tokens';
import type { TokenPair } from './types';

declare module 'axios' {
  interface AxiosRequestConfig {
    /** Send no token and never refresh: public endpoints and the new-account flows. */
    anonymous?: boolean;
    /** Send the token, but don't refresh it and retry when it is rejected. */
    skipRefresh?: boolean;
    /** Set on the one retry a request gets after a refresh. */
    _retry?: boolean;
  }
}

export const api = axios.create({ baseURL: API_BASE_URL, timeout: 30_000 });

// Refresh calls bypass the interceptors below, so a rejected refresh token
// can never start another refresh.
const refreshClient = axios.create({ baseURL: API_BASE_URL, timeout: 15_000 });

let refreshing: Promise<string | null> | null = null;

async function requestNewAccessToken(): Promise<string | null> {
  const refresh = getRefreshToken();
  if (!refresh) return null;
  try {
    const { data } = await refreshClient.post<TokenPair>('/auth/refresh/', { refresh });
    saveRefreshedTokens(refresh, data);
    return data.access;
  } catch (error) {
    // A rejected refresh token (expired, rotated or revoked) ends the session.
    // Network errors and rate limits keep it for a later attempt.
    const status = axios.isAxiosError(error) ? error.response?.status : undefined;
    if (status === 400 || status === 401) {
      clearTokens();
      notifySessionExpired();
    }
    return null;
  }
}

/**
 * Get a new access token. Concurrent callers share one request: with
 * rotation, a second refresh using the same token would be rejected.
 */
export function refreshAccessToken(): Promise<string | null> {
  refreshing ??= requestNewAccessToken().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

api.interceptors.request.use((config) => {
  const access = getAccessToken();
  if (access && !config.anonymous) config.headers.Authorization = `Bearer ${access}`;
  return config;
});

api.interceptors.response.use(undefined, async (error: unknown) => {
  const config = axios.isAxiosError(error) ? error.config : undefined;
  const status = axios.isAxiosError(error) ? error.response?.status : undefined;
  if (!config || status !== 401 || config.anonymous || config.skipRefresh || config._retry) {
    throw toApiError(error);
  }

  // Each request is retried at most once, so a rejected token can't loop.
  config._retry = true;
  const current = getAccessToken();
  const sentToken = config.headers.Authorization;
  // Another request may have refreshed the token while this one was in flight.
  const access = current && sentToken !== `Bearer ${current}` ? current : await refreshAccessToken();
  if (!access) throw toApiError(error);
  return api(config);
});
