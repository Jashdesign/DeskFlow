import { HttpResponse, http } from 'msw';
import { setupServer } from 'msw/node';

/** Matches an API path on any origin, e.g. apiUrl('/auth/me/'). */
export function apiUrl(path: string) {
  return `*/api/v1${path}`;
}

const defaultHandlers = [
  // Polled by the notification bell on every signed-in page.
  http.get(apiUrl('/organizations/:slug/notifications/unread-count/'), () => HttpResponse.json({ unread_count: 0 })),
  http.get(apiUrl('/public/:slug/notifications/unread-count/'), () => HttpResponse.json({ unread_count: 0 })),
  // Emailed links are checked when their page opens; they're valid unless a test says otherwise.
  http.post(apiUrl('/invitations/check/'), () => new HttpResponse(null, { status: 204 })),
  http.post(apiUrl('/public/:slug/ticket-submissions/check/'), () => new HttpResponse(null, { status: 204 })),
];

export const server = setupServer(...defaultHandlers);
