/**
 * The access token lives only in memory. The refresh token is kept in
 * sessionStorage so a reload of the tab can restore the session; it is never
 * written to localStorage, cookies, URLs or logs.
 */
const REFRESH_KEY = 'deskflow.refresh';

let accessToken: string | null = null;

export function getAccessToken() {
  return accessToken;
}

export function getRefreshToken() {
  return sessionStorage.getItem(REFRESH_KEY);
}

export function saveTokens(tokens: { access: string; refresh?: string }) {
  accessToken = tokens.access;
  if (tokens.refresh) sessionStorage.setItem(REFRESH_KEY, tokens.refresh);
}

export function clearTokens() {
  accessToken = null;
  sessionStorage.removeItem(REFRESH_KEY);
}

const expiryListeners = new Set<() => void>();

/** Called when the server rejects the refresh token, so the session is over. */
export function onSessionExpired(listener: () => void) {
  expiryListeners.add(listener);
  return () => {
    expiryListeners.delete(listener);
  };
}

export function notifySessionExpired() {
  expiryListeners.forEach((listener) => listener());
}
