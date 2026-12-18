import { screen, waitFor, within } from '@testing-library/react';
import { HttpResponse, http } from 'msw';
import { beforeEach, describe, expect, it } from 'vitest';

import { notification, paginated, staffTicket } from '@/test/fixtures';
import { joinOrganization, renderApp, signInAs } from '@/test/render';
import { apiUrl, server } from '@/test/server';

const unread = [
  notification(),
  notification({ id: 2, title: 'New reply on ticket #8', message: 'Thanks!', ticket_number: 8 }),
];

beforeEach(() => {
  signInAs();
  joinOrganization('AGENT');
  server.use(
    http.get(apiUrl('/organizations/acme/tickets/'), () => HttpResponse.json(paginated([]))),
    http.get(apiUrl('/organizations/acme/members/'), () => HttpResponse.json(paginated([]))),
    http.get(apiUrl('/organizations/acme/categories/'), () => HttpResponse.json(paginated([]))),
  );
});

describe('notifications', () => {
  it('shows the unread count, and opening one marks it read and goes to its ticket', async () => {
    let unreadCount = 2;
    const marked: string[] = [];
    server.use(
      http.get(apiUrl('/organizations/acme/notifications/unread-count/'), () => HttpResponse.json({ unread_count: unreadCount })),
      http.get(apiUrl('/organizations/acme/notifications/'), () => HttpResponse.json(paginated(unread))),
      http.post(apiUrl('/organizations/acme/notifications/:id/read/'), ({ params }) => {
        marked.push(String(params.id));
        unreadCount = 1;
        return HttpResponse.json({ ...unread[0], is_read: true });
      }),
      http.get(apiUrl('/organizations/acme/tickets/7/'), () => HttpResponse.json(staffTicket())),
    );
    const { user, router } = renderApp('/app/dashboard');

    await user.click(await screen.findByRole('button', { name: 'Notifications, 2 unread' }));
    const panel = await screen.findByRole('region', { name: 'Recent notifications' });
    await user.click(await within(panel).findByText('Ticket #7 was assigned to you'));

    await waitFor(() => expect(router.state.location.pathname).toBe('/app/tickets/7'));
    expect(marked).toEqual(['1']);
    expect(await screen.findByRole('button', { name: 'Notifications, 1 unread' })).toBeInTheDocument();
  });

  it('marks everything as read from the notification centre', async () => {
    let read = false;
    server.use(
      http.get(apiUrl('/organizations/acme/notifications/unread-count/'), () =>
        HttpResponse.json({ unread_count: read ? 0 : 2 }),
      ),
      http.get(apiUrl('/organizations/acme/notifications/'), () =>
        HttpResponse.json(paginated(unread.map((item) => ({ ...item, is_read: read })))),
      ),
      http.post(apiUrl('/organizations/acme/notifications/read-all/'), () => {
        read = true;
        return HttpResponse.json({ updated: 2 });
      }),
    );
    const { user } = renderApp('/app/notifications');

    expect(await screen.findByText('2 unread')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Mark all as read' }));

    expect(await screen.findByText('2 notifications marked as read.')).toBeInTheDocument();
    expect(await screen.findByText('Nothing unread')).toBeInTheDocument();
    expect(screen.queryByText(/\(unread\)/)).not.toBeInTheDocument();
  });

  it('saves each preference channel on its own', async () => {
    const patches: unknown[] = [];
    server.use(
      http.get(apiUrl('/organizations/acme/notification-preferences/'), () =>
        HttpResponse.json({ in_app_enabled: true, email_enabled: true }),
      ),
      http.patch(apiUrl('/organizations/acme/notification-preferences/'), async ({ request }) => {
        const changes = (await request.json()) as object;
        patches.push(changes);
        return HttpResponse.json({ in_app_enabled: true, email_enabled: true, ...changes });
      }),
    );
    const { user } = renderApp('/app/settings/notifications');

    const email = await screen.findByRole('switch', { name: 'Email notifications' });
    expect(email).toHaveAttribute('aria-checked', 'true');
    await user.click(email);

    expect(await screen.findByText('Notification preferences saved.')).toBeInTheDocument();
    expect(email).toHaveAttribute('aria-checked', 'false');
    expect(patches).toEqual([{ email_enabled: false }]);
  });
});
