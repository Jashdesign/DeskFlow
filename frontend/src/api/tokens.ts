import type { TokenPair } from './types';

/**
 * The access token lives only in memory. The refresh token is kept in
 * sessionStorage so a reload of the tab can restore the session; it is never
 * written to localStorage, cookies, URLs or logs.
 *
 * Chrome's "Duplicate tab" copies sessionStorage, so a duplicated tab starts
 * with the same refresh token. Whichever tab refreshed first would leave the
 * other holding a blacklisted token, so a refreshed token is handed to the
 * other tabs of the same sign-in over a BroadcastChannel. Its name is random
 * per sign-in: tabs of other sign-ins never receive the token.
 */
const REFRESH_KEY = 'deskflow.refresh';
const SESSION_KEY = 'deskflow.session';

interface Rotation {
  previous: string;
  refresh: string;
}

let accessToken: string | null = null;
let sessionChannel: BroadcastChannel | null = null;

function joinSession(id: string) {
  sessionChannel = new BroadcastChannel(`deskflow.session.${id}`);
  sessionChannel.onmessage = ({ data }: MessageEvent<Rotation>) => {
    // Only a tab still holding the rotated token takes the new one, so a late
    // message can never bring back an older token.
    if (data.previous === getRefreshToken()) sessionStorage.setItem(REFRESH_KEY, data.refresh);
  };
}

const restoredSession = sessionStorage.getItem(SESSION_KEY);
if (restoredSession) joinSession(restoredSession);

export function getAccessToken() {
  return accessToken;
}

export function getRefreshToken() {
  return sessionStorage.getItem(REFRESH_KEY);
}

/** Stores the tokens of a new sign-in, in a session of its own. */
export function startSession(tokens: TokenPair) {
  clearTokens();
  accessToken = tokens.access;
  sessionStorage.setItem(REFRESH_KEY, tokens.refresh);
  const id = crypto.getRandomValues(new Uint32Array(4)).join('-');
  sessionStorage.setItem(SESSION_KEY, id);
  joinSession(id);
}

/** Stores refreshed tokens and hands the new refresh token to the session's other tabs. */
export function saveRefreshedTokens(previous: string, tokens: TokenPair) {
  accessToken = tokens.access;
  sessionStorage.setItem(REFRESH_KEY, tokens.refresh);
  sessionChannel?.postMessage({ previous, refresh: tokens.refresh } satisfies Rotation);
}

export function clearTokens() {
  accessToken = null;
  sessionStorage.removeItem(REFRESH_KEY);
  sessionStorage.removeItem(SESSION_KEY);
  sessionChannel?.close();
  sessionChannel = null;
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
