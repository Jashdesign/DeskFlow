import { api, refreshAccessToken } from './client';
import { ApiError } from './errors';
import { getRefreshToken } from './tokens';
import type { CurrentUser, Detail, TokenPair } from './types';

export async function login(email: string, password: string) {
  const { data } = await api.post<TokenPair>('/auth/login/', { email, password }, { anonymous: true });
  return data;
}

export async function getCurrentUser() {
  const { data } = await api.get<CurrentUser>('/auth/me/');
  return data;
}

/** Blacklists this session's refresh token on the server. */
export async function revokeRefreshToken() {
  const refresh = getRefreshToken();
  if (!refresh) return;
  try {
    await api.post<Detail>('/auth/logout/', { refresh }, { skipRefresh: true });
  } catch (error) {
    if (!(error instanceof ApiError && error.status === 401)) throw error;
    // The access token had expired. Refreshing rotates the refresh token, so
    // the new one is the token that has to be revoked.
    if (await refreshAccessToken()) {
      await api.post<Detail>('/auth/logout/', { refresh: getRefreshToken() }, { skipRefresh: true });
    }
  }
}

export async function requestPasswordReset(email: string) {
  const { data } = await api.post<Detail>('/auth/password-reset/', { email }, { anonymous: true });
  return data;
}

export async function confirmPasswordReset(body: { uid: string; token: string; new_password: string }) {
  const { data } = await api.post<Detail>('/auth/password-reset/confirm/', body, { anonymous: true });
  return data;
}
