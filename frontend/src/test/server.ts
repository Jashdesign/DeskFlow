import { HttpResponse, http } from 'msw';
import { setupServer } from 'msw/node';

/** Matches an API path on any origin, e.g. apiUrl('/auth/me/'). */
export function apiUrl(path: string) {
  return `*/api/v1${path}`;
}

// Polled by the notification bell on every signed-in page.
const defaultHandlers = [
  http.get(apiUrl('/organizations/:slug/notifications/unread-count/'), () => HttpResponse.json({ unread_count: 0 })),
  http.get(apiUrl('/public/:slug/notifications/unread-count/'), () => HttpResponse.json({ unread_count: 0 })),
];

export const server = setupServer(...defaultHandlers);
