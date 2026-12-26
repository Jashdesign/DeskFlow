import { useSyncExternalStore } from 'react';

export type Theme = 'light' | 'dark' | 'system';

// index.html applies the same rule before the first paint, so keep the two in step.
const STORAGE_KEY = 'deskflow-theme';
const SYSTEM_DARK = '(prefers-color-scheme: dark)';
const listeners = new Set<() => void>();

/** The choice saved in this browser; without one the system setting applies. */
export function getTheme(): Theme {
  const saved = localStorage.getItem(STORAGE_KEY);
  return saved === 'light' || saved === 'dark' ? saved : 'system';
}

function applyTheme() {
  const theme = getTheme();
  const dark = theme === 'dark' || (theme === 'system' && window.matchMedia(SYSTEM_DARK).matches);
  document.documentElement.classList.toggle('dark', dark);
}

function changed() {
  applyTheme();
  listeners.forEach((listener) => listener());
}

export function setTheme(theme: Theme) {
  if (theme === 'system') localStorage.removeItem(STORAGE_KEY);
  else localStorage.setItem(STORAGE_KEY, theme);
  changed();
}

/** Follows changes to the system setting and choices made in other tabs. Call once at startup. */
export function watchTheme() {
  window.matchMedia(SYSTEM_DARK).addEventListener('change', applyTheme);
  window.addEventListener('storage', (event) => {
    if (event.key === STORAGE_KEY || event.key === null) changed();
  });
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useTheme() {
  return useSyncExternalStore(subscribe, getTheme);
}
