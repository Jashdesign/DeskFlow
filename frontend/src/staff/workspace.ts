/**
 * The staff workspace (organization slug) chosen at sign-in, kept for this
 * tab only. It just says which organization to open: the API checks the
 * membership on every request.
 */
const WORKSPACE_KEY = 'deskflow.workspace';
// Pre-fills the sign-in form next time. A slug only, never a token.
const LAST_WORKSPACE_KEY = 'deskflow.last-workspace';

export function getWorkspace() {
  return sessionStorage.getItem(WORKSPACE_KEY);
}

export function setWorkspace(slug: string) {
  sessionStorage.setItem(WORKSPACE_KEY, slug);
  localStorage.setItem(LAST_WORKSPACE_KEY, slug);
}

export function clearWorkspace() {
  sessionStorage.removeItem(WORKSPACE_KEY);
}

export function getLastWorkspace() {
  return localStorage.getItem(LAST_WORKSPACE_KEY) ?? '';
}
