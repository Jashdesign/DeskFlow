import { screen, waitFor, within } from '@testing-library/react';
import { HttpResponse, http } from 'msw';
import { beforeEach, describe, expect, it } from 'vitest';

import type { Employee } from '@/api/types';
import { admin, agent, customer, membership, paginated, staffTicket } from '@/test/fixtures';
import { joinOrganization, renderApp, signInAs } from '@/test/render';
import { apiUrl, server } from '@/test/server';

const employees: Employee[] = [admin, agent].map((person, index) => ({
  ...person,
  role: index === 0 ? 'ADMIN' : 'AGENT',
  is_active: true,
  created_at: '2026-01-05T09:00:00Z',
  updated_at: '2026-01-05T09:00:00Z',
}));

beforeEach(() => {
  signInAs();
  joinOrganization('ADMIN');
  server.use(
    http.get(apiUrl('/organizations/acme/members/'), () => HttpResponse.json(paginated(employees))),
    http.get(apiUrl('/organizations/acme/categories/'), () =>
      HttpResponse.json(
        paginated([
          { id: 3, name: 'Hardware', is_active: true, created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z' },
          { id: 4, name: 'Billing', is_active: true, created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z' },
        ]),
      ),
    ),
  );
});

describe('staff dashboard', () => {
  it('shows the counts the API reports for each filtered ticket list', async () => {
    const COUNTS: Record<string, number> = {
      'status=OPEN': 12,
      'status=IN_PROGRESS': 5,
      'status=WAITING_ON_CUSTOMER': 2,
      'status=OPEN&unassigned=true': 3,
      'status=OPEN&assigned_to=10': 4,
      'status=IN_PROGRESS&assigned_to=10': 1,
      '': 30,
    };
    server.use(
      http.get(apiUrl('/organizations/acme/tickets/'), ({ request }) => {
        const params = new URL(request.url).searchParams;
        const key = ['status', 'unassigned', 'assigned_to']
          .filter((name) => params.has(name))
          .map((name) => `${name}=${params.get(name)}`)
          .join('&');
        return HttpResponse.json(paginated(key ? [] : [staffTicket()], COUNTS[key]));
      }),
    );
    renderApp('/app/dashboard');

    const counts = await screen.findByRole('list', { name: 'Ticket counts' });
    const card = (name: RegExp) => within(counts).getByRole('link', { name });
    await waitFor(() => expect(card(/^Open\s*\d+$/)).toHaveTextContent('12'));
    expect(card(/^In progress\s*\d+$/)).toHaveTextContent('5');
    expect(card(/^Waiting on customer/)).toHaveTextContent('2');
    expect(card(/^Open and unassigned/)).toHaveTextContent('3');
    expect(card(/^Open and assigned to you/)).toHaveTextContent('4');
    expect(card(/^In progress and assigned to you/)).toHaveTextContent('1');
    expect(card(/^Open and unassigned/)).toHaveAttribute('href', '/app/tickets?status=OPEN&assignee=unassigned');
    expect(await screen.findByRole('link', { name: /Printer offline/ })).toHaveAttribute('href', '/app/tickets/7');
  });
});

describe("an agent's dashboard", () => {
  it('lists their open and in-progress tickets in Your queue, most recently updated first', async () => {
    joinOrganization('AGENT');
    server.use(
      http.get(apiUrl('/organizations/acme/tickets/'), ({ request }) => {
        const params = new URL(request.url).searchParams;
        if (params.get('assigned_to') !== '10') return HttpResponse.json(paginated([]));
        const ticket =
          params.get('status') === 'OPEN'
            ? staffTicket({ number: 8, subject: 'Refund not received', updated_at: '2026-12-03T10:00:00Z' })
            : staffTicket({ number: 9, subject: 'Laptop will not charge', status: 'IN_PROGRESS', updated_at: '2026-12-04T10:00:00Z' });
        return HttpResponse.json(paginated([ticket]));
      }),
    );
    renderApp('/app/dashboard');

    const queue = (await screen.findByRole('heading', { name: 'Your queue' })).closest('section') ?? document.body;
    await waitFor(() => expect(within(queue).getAllByRole('link', { name: /^#\d/ })).toHaveLength(2));
    expect(within(queue).getAllByRole('link', { name: /^#\d/ }).map((link) => link.getAttribute('href'))).toEqual([
      '/app/tickets/9',
      '/app/tickets/8',
    ]);
    expect(within(queue).getByRole('link', { name: /All yours/ })).toHaveAttribute('href', '/app/tickets?assignee=me');
  });
});

describe('membership changes', () => {
  it('leave the workspace as soon as a request shows the employee was deactivated', async () => {
    const NOT_A_MEMBER = { detail: 'You are not an active member of this organization.' };
    let deactivated = false;
    server.use(
      http.get(apiUrl('/organizations/acme/membership/'), () =>
        deactivated ? HttpResponse.json(NOT_A_MEMBER, { status: 403 }) : HttpResponse.json(membership('AGENT')),
      ),
      http.get(apiUrl('/organizations/acme/tickets/'), () =>
        deactivated ? HttpResponse.json(NOT_A_MEMBER, { status: 403 }) : HttpResponse.json(paginated([staffTicket()])),
      ),
    );
    const { user } = renderApp('/app/tickets');
    expect(await screen.findByRole('link', { name: /Printer offline/ })).toBeInTheDocument();

    deactivated = true;
    await user.click(screen.getAllByRole('link', { name: 'Dashboard' })[0]);

    expect(await screen.findByText('This account isn\'t an active member of the "acme" workspace.')).toBeInTheDocument();
  });
});

describe('ticket list', () => {
  it('keeps the filters in the URL and sends them to the API', async () => {
    const requests: string[] = [];
    server.use(
      http.get(apiUrl('/organizations/acme/tickets/'), ({ request }) => {
        requests.push(new URL(request.url).search);
        return HttpResponse.json(paginated([staffTicket()]));
      }),
    );
    const { user, router } = renderApp('/app/tickets?priority=HIGH&status=bogus');

    expect(await screen.findByRole('link', { name: /Printer offline/ })).toBeInTheDocument();
    // Values the API wouldn't accept are ignored.
    expect(requests.at(-1)).toBe('?priority=HIGH&page=1');

    await user.selectOptions(screen.getByRole('combobox', { name: 'Status' }), 'WAITING_ON_CUSTOMER');
    await user.selectOptions(screen.getByRole('combobox', { name: 'Assignee' }), 'unassigned');
    await waitFor(() => expect(requests.at(-1)).toBe('?status=WAITING_ON_CUSTOMER&priority=HIGH&page=1&unassigned=true'));
    expect(router.state.location.search).toBe('?priority=HIGH&status=WAITING_ON_CUSTOMER&assignee=unassigned');

    await user.type(screen.getByRole('searchbox', { name: 'Search tickets' }), 'printer');
    await waitFor(() => expect(requests.at(-1)).toContain('search=printer'));
    expect(router.state.location.search).toContain('search=printer');

    await user.click(screen.getByRole('button', { name: 'Clear filters' }));
    await waitFor(() => expect(router.state.location.search).toBe(''));
  });
});

describe('ticket detail', () => {
  function serveTicket() {
    const ticket = staffTicket({
      comments: [
        {
          id: 1,
          author: customer,
          body: 'Still broken.\n<img src=x onerror="alert(1)">',
          is_internal: false,
          created_at: '2026-12-02T09:00:00Z',
          attachments: [],
        },
        {
          id: 2,
          author: agent,
          body: 'Checked the toner already.',
          is_internal: true,
          created_at: '2026-12-02T09:30:00Z',
          attachments: [],
        },
      ],
    });
    server.use(http.get(apiUrl('/organizations/acme/tickets/7/'), () => HttpResponse.json(ticket)));
    return ticket;
  }

  it('shows comment text as plain text and marks internal notes', async () => {
    serveTicket();
    renderApp('/app/tickets/7');

    expect(await screen.findByRole('heading', { name: '#7 Printer offline' })).toBeInTheDocument();
    expect(screen.getByText(/<img src=x onerror="alert\(1\)">/)).toBeInTheDocument();
    expect(document.querySelector('img')).toBeNull();
    const note = screen.getByText('Checked the toner already.').closest('article');
    expect(note).not.toBeNull();
    expect(within(note as HTMLElement).getByText('Internal note')).toBeInTheDocument();
  });

  it('adds internal notes and updates the ticket fields', async () => {
    const ticket = serveTicket();
    let comment: { body: FormDataEntryValue | null; isInternal: FormDataEntryValue | null } | null = null;
    let patch: unknown = null;
    server.use(
      http.post(apiUrl('/organizations/acme/tickets/7/comments/'), async ({ request }) => {
        const form = await request.formData();
        comment = { body: form.get('body'), isInternal: form.get('is_internal') };
        return HttpResponse.json({}, { status: 201 });
      }),
      http.patch(apiUrl('/organizations/acme/tickets/7/'), async ({ request }) => {
        patch = await request.json();
        return HttpResponse.json({ ...ticket, status: 'RESOLVED' });
      }),
      http.get(apiUrl('/organizations/acme/tickets/'), () => HttpResponse.json(paginated([]))),
    );
    const { user } = renderApp('/app/tickets/7');

    await user.click(await screen.findByRole('button', { name: 'Internal note' }));
    await user.type(screen.getByRole('textbox', { name: 'Internal note' }), 'Customer is a VIP.');
    await user.click(screen.getByRole('button', { name: 'Add internal note' }));
    await waitFor(() => expect(comment).toEqual({ body: 'Customer is a VIP.', isInternal: 'true' }));
    expect(await screen.findByText('Internal note added.')).toBeInTheDocument();

    await user.selectOptions(screen.getByRole('combobox', { name: 'Status' }), 'RESOLVED');
    await waitFor(() => expect(patch).toEqual({ status: 'RESOLVED' }));
    await waitFor(() => expect(screen.getByRole('combobox', { name: 'Status' })).toHaveValue('RESOLVED'));
  });

  it('describes the history, including automatic changes', async () => {
    serveTicket();
    server.use(
      http.get(apiUrl('/organizations/acme/tickets/7/history/'), () =>
        HttpResponse.json(
          paginated([
            { id: 2, event: 'ASSIGNEE_CHANGED', old_value: '', new_value: 'sam@acme.test', actor: null, created_at: '2026-12-01T10:00:01Z' },
            { id: 1, event: 'CREATED', old_value: '', new_value: '', actor: customer, created_at: '2026-12-01T10:00:00Z' },
          ]),
        ),
      ),
    );
    const { user } = renderApp('/app/tickets/7');

    await user.click(await screen.findByRole('tab', { name: 'History' }));
    expect(await screen.findByText('assigned the ticket to sam@acme.test')).toBeInTheDocument();
    expect(screen.getByText('DeskFlow automation')).toBeInTheDocument();
    expect(screen.getByText('opened the ticket')).toBeInTheDocument();
  });

  it('says so when the ticket is not in this workspace', async () => {
    server.use(
      http.get(apiUrl('/organizations/acme/tickets/99/'), () => HttpResponse.json({ detail: 'No Ticket matches the given query.' }, { status: 404 })),
    );
    renderApp('/app/tickets/99');
    expect(await screen.findByRole('heading', { name: 'Ticket not found' })).toBeInTheDocument();
  });
});
