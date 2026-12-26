import { screen, waitFor, within } from '@testing-library/react';
import { HttpResponse, http } from 'msw';
import { beforeEach, describe, expect, it } from 'vitest';

import { adminUser, customerTicket, customerUser, membership, organization, paginated } from '@/test/fixtures';
import { joinOrganization, renderApp, signInAs } from '@/test/render';
import { apiUrl, server } from '@/test/server';

const ACCOUNT_EXISTS = 'An account already exists for this email address. Log in to confirm your request.';
const NOT_A_MEMBER = { detail: 'You are not an active member of this organization.' };

beforeEach(() => {
  server.use(
    http.get(apiUrl('/public/acme/organization/'), () => HttpResponse.json(organization)),
    http.get(apiUrl('/public/acme/categories/'), () => HttpResponse.json([{ id: 3, name: 'Hardware' }])),
  );
});

describe('customer portal', () => {
  it("says so when the organization doesn't exist", async () => {
    server.use(
      http.get(apiUrl('/public/ghost/organization/'), () => HttpResponse.json({ detail: 'Organization not found.' }, { status: 404 })),
    );
    renderApp('/portal/ghost');
    expect(await screen.findByRole('heading', { name: 'Support portal not found' })).toBeInTheDocument();
  });

  it('lets visitors send a request, confirmed later by email, without any token', async () => {
    let submission: { authorization: string | null; body: unknown } | null = null;
    server.use(
      http.post(apiUrl('/public/acme/ticket-submissions/'), async ({ request }) => {
        submission = { authorization: request.headers.get('Authorization'), body: await request.json() };
        return HttpResponse.json({ detail: 'Check your email to confirm your request.' }, { status: 202 });
      }),
    );
    const { user } = renderApp('/portal/acme/tickets/new');

    await user.type(await screen.findByLabelText('Email'), 'casey@example.test');
    await user.type(screen.getByLabelText('First name'), 'Casey');
    await user.type(screen.getByLabelText('Last name'), 'Customer');
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Category' }), 'Hardware');
    await user.type(screen.getByLabelText('Subject'), 'Printer offline');
    await user.type(screen.getByLabelText('Description'), 'It shows error 42.');
    await user.click(screen.getByRole('button', { name: 'Send request' }));

    expect(await screen.findByRole('heading', { name: 'Check your email to confirm your request.' })).toBeInTheDocument();
    expect(submission).toEqual({
      authorization: null,
      body: {
        email: 'casey@example.test',
        first_name: 'Casey',
        last_name: 'Customer',
        category: 3,
        subject: 'Printer offline',
        description: 'It shows error 42.',
      },
    });
  });

  it('shows staff members a pointer to the staff app instead of customer pages', async () => {
    signInAs(adminUser);
    joinOrganization('ADMIN');
    renderApp('/portal/acme/dashboard');
    expect(await screen.findByText("You're signed in as a staff member of Acme Support")).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open the staff app' })).toHaveAttribute('href', '/app/login?workspace=acme');
  });
});

describe('signed-in customers', () => {
  beforeEach(() => {
    signInAs(customerUser);
    joinOrganization('CUSTOMER');
  });

  it('see counts of their own tickets by status', async () => {
    const COUNTS: Record<string, number> = { OPEN: 2, IN_PROGRESS: 1, WAITING_ON_CUSTOMER: 1, RESOLVED: 4 };
    server.use(
      http.get(apiUrl('/public/acme/tickets/'), ({ request }) => {
        const status = new URL(request.url).searchParams.get('status');
        return status
          ? HttpResponse.json(paginated([], COUNTS[status]))
          : HttpResponse.json(paginated([customerTicket()], 8));
      }),
    );
    renderApp('/portal/acme/dashboard');

    const card = async (name: RegExp) => screen.findByRole('link', { name });
    await waitFor(async () => expect(await card(/^Waiting for your reply/)).toHaveTextContent('1'));
    expect(await card(/^Open/)).toHaveTextContent('2');
    expect(await card(/^Resolved/)).toHaveTextContent('4');
    expect(await card(/^Resolved/)).toHaveAttribute('href', '/portal/acme/tickets?status=RESOLVED');
    expect(await screen.findByRole('link', { name: /Printer offline/ })).toHaveAttribute('href', '/portal/acme/tickets/7');
  });

  it('read the public conversation and reply to it', async () => {
    let reply: FormDataEntryValue | null = null;
    server.use(
      http.get(apiUrl('/public/acme/tickets/7/'), () =>
        HttpResponse.json(
          customerTicket({
            status: 'WAITING_ON_CUSTOMER',
            comments: [
              {
                id: 1,
                author_name: 'Sam Agent',
                from_support: true,
                body: 'Could you send a photo?\n<b>thanks</b>',
                created_at: '2026-12-02T09:00:00Z',
                attachments: [],
              },
            ],
          }),
        ),
      ),
      http.post(apiUrl('/public/acme/tickets/7/comments/'), async ({ request }) => {
        reply = (await request.formData()).get('body');
        return HttpResponse.json({}, { status: 201 });
      }),
    );
    const { user } = renderApp('/portal/acme/tickets/7');

    expect(await screen.findByRole('heading', { name: '#7 Printer offline' })).toBeInTheDocument();
    expect(screen.getByText('The support team is waiting for your reply.')).toBeInTheDocument();
    const message = screen.getByText(/Could you send a photo\?/).closest('article') as HTMLElement;
    expect(within(message).getByText('Support team')).toBeInTheDocument();
    expect(within(message).getByText(/<b>thanks<\/b>/)).toBeInTheDocument();
    expect(screen.queryByText(/priority/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/internal/i)).not.toBeInTheDocument();

    await user.type(screen.getByRole('textbox', { name: 'Reply' }), 'Photo attached soon.');
    await user.click(screen.getByRole('button', { name: 'Send reply' }));
    await waitFor(() => expect(reply).toBe('Photo attached soon.'));
    expect(await screen.findByText('Your reply was sent.')).toBeInTheDocument();
  });

  it("can't reply to a closed ticket", async () => {
    server.use(http.get(apiUrl('/public/acme/tickets/7/'), () => HttpResponse.json(customerTicket({ status: 'CLOSED' }))));
    renderApp('/portal/acme/tickets/7');

    expect(await screen.findByText('This ticket is closed')).toBeInTheDocument();
    expect(screen.queryByRole('textbox', { name: 'Reply' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Close ticket' })).not.toBeInTheDocument();
  });
});

describe('confirming a visitor request', () => {
  it('says as soon as the page opens that a link was already used', async () => {
    server.use(
      http.post(apiUrl('/public/acme/ticket-submissions/check/'), () =>
        HttpResponse.json({ token: ['This request has already been confirmed.'] }, { status: 400 }),
      ),
    );
    renderApp('/portal/acme/confirm-request/request-token');

    expect(await screen.findByRole('heading', { name: "This link can't be used" })).toBeInTheDocument();
    expect(screen.getByText('This request has already been confirmed.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Send a new request' })).toHaveAttribute('href', '/portal/acme/tickets/new');
    expect(screen.queryByLabelText('Password')).not.toBeInTheDocument();
  });

  it('creates the account with a password, sending no token', async () => {
    let confirmation: { authorization: string | null; body: unknown } | null = null;
    server.use(
      http.post(apiUrl('/public/acme/ticket-submissions/confirm/'), async ({ request }) => {
        confirmation = { authorization: request.headers.get('Authorization'), body: await request.json() };
        return HttpResponse.json(customerTicket(), { status: 201 });
      }),
    );
    const { user } = renderApp('/portal/acme/confirm-request/request-token');

    await user.type(await screen.findByLabelText('Password'), 'a-long-passphrase');
    await user.type(screen.getByLabelText('Confirm password'), 'a-long-passphrase');
    await user.click(screen.getByRole('button', { name: 'Create account and confirm' }));

    expect(await screen.findByRole('heading', { name: 'Your request was sent' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Sign in to follow your ticket' })).toBeInTheDocument();
    expect(confirmation).toEqual({
      authorization: null,
      body: { token: 'request-token', password: 'a-long-passphrase', confirm_password: 'a-long-passphrase' },
    });
  });

  it('has an existing account sign in and confirm with its token instead of creating another', async () => {
    const confirmations: { authorization: string | null; body: unknown }[] = [];
    let isCustomer = false;
    server.use(
      http.post(apiUrl('/public/acme/ticket-submissions/confirm/'), async ({ request }) => {
        const authorization = request.headers.get('Authorization');
        confirmations.push({ authorization, body: await request.json() });
        if (!authorization) return HttpResponse.json({ non_field_errors: [ACCOUNT_EXISTS] }, { status: 400 });
        isCustomer = true;
        return HttpResponse.json(customerTicket(), { status: 201 });
      }),
      http.post(apiUrl('/auth/login/'), () => HttpResponse.json({ access: 'customer-access', refresh: 'customer-refresh' })),
      http.get(apiUrl('/auth/me/'), () => HttpResponse.json(customerUser)),
      http.get(apiUrl('/organizations/acme/membership/'), () =>
        isCustomer ? HttpResponse.json(membership('CUSTOMER')) : HttpResponse.json(NOT_A_MEMBER, { status: 403 }),
      ),
    );
    const { user } = renderApp('/portal/acme/confirm-request/request-token');

    await user.type(await screen.findByLabelText('Password'), 'a-long-passphrase');
    await user.type(screen.getByLabelText('Confirm password'), 'a-long-passphrase');
    await user.click(screen.getByRole('button', { name: 'Create account and confirm' }));

    expect(await screen.findByRole('heading', { name: 'Sign in to confirm' })).toBeInTheDocument();
    expect(screen.getByText(ACCOUNT_EXISTS)).toBeInTheDocument();
    await user.type(screen.getByLabelText('Email'), 'casey@example.test');
    await user.type(screen.getByLabelText('Password'), 'existing-password');
    await user.click(screen.getByRole('button', { name: 'Sign in and confirm' }));

    expect(await screen.findByRole('heading', { name: 'Your request was sent' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'View your ticket' })).toHaveAttribute('href', '/portal/acme/tickets/7');
    expect(confirmations).toEqual([
      expect.objectContaining({ authorization: null }),
      { authorization: 'Bearer customer-access', body: { token: 'request-token' } },
    ]);
  });
});
