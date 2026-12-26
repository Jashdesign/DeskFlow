import { screen } from '@testing-library/react';
import { HttpResponse, http } from 'msw';
import { describe, expect, it } from 'vitest';

import { organization } from '@/test/fixtures';
import { renderApp } from '@/test/render';
import { apiUrl, server } from '@/test/server';

const REGISTERED = {
  message: 'Registration successful. Check your email to verify your account.',
  organization: { ...organization, email: 'help@acme.test', portal_url: 'http://localhost:5173/portal/acme' },
  admin: { email: 'alex@acme.test', verification_required: true },
};

async function fillRegistration(user: ReturnType<typeof renderApp>['user'], confirmation: string) {
  await user.type(await screen.findByLabelText('Company name'), 'Acme Support');
  await user.type(screen.getByLabelText('Company email'), 'help@acme.test');
  await user.type(screen.getByLabelText('First name'), 'Alex');
  await user.type(screen.getByLabelText('Last name'), 'Admin');
  await user.type(screen.getByLabelText('Your email'), 'alex@acme.test');
  await user.type(screen.getByLabelText('Password'), 'a-long-passphrase');
  await user.type(screen.getByLabelText('Confirm password'), confirmation);
}

describe('public website', () => {
  it('leads to registration and staff sign-in without marketing numbers or pricing', async () => {
    renderApp('/');
    expect(await screen.findByRole('heading', { level: 1 })).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: /Register your company/ })[0]).toHaveAttribute('href', '/register');
    expect(screen.getAllByRole('link', { name: 'Staff sign in' })[0]).toHaveAttribute('href', '/app/login');
    expect(screen.queryByText(/pricing|per month|testimonial/i)).not.toBeInTheDocument();
  });
});

describe('company registration', () => {
  it('checks the form before sending it and shows the API field errors next to the fields', async () => {
    const bodies: unknown[] = [];
    server.use(
      http.post(apiUrl('/organizations/register/'), async ({ request }) => {
        bodies.push(await request.json());
        return HttpResponse.json({ admin_email: ['A user with this email address already exists.'] }, { status: 400 });
      }),
    );
    const { user } = renderApp('/register');

    await fillRegistration(user, 'something-else');
    await user.click(screen.getByRole('button', { name: /Register/ }));
    expect(await screen.findByText('Passwords do not match.')).toBeInTheDocument();
    expect(bodies).toHaveLength(0);

    await user.clear(screen.getByLabelText('Confirm password'));
    await user.type(screen.getByLabelText('Confirm password'), 'a-long-passphrase');
    await user.click(screen.getByRole('button', { name: /Register/ }));
    expect(await screen.findByText('A user with this email address already exists.')).toBeInTheDocument();
    expect(screen.getByLabelText('Your email')).toHaveAttribute('aria-invalid', 'true');
    // Optional fields left empty are not sent.
    expect(bodies[0]).not.toHaveProperty('website');
    expect(bodies[0]).not.toHaveProperty('contact_number');
  });

  it('shows the new workspace and asks the admin to verify their email', async () => {
    server.use(http.post(apiUrl('/organizations/register/'), () => HttpResponse.json(REGISTERED, { status: 201 })));
    const { user } = renderApp('/register');

    await fillRegistration(user, 'a-long-passphrase');
    await user.click(screen.getByRole('button', { name: /Register/ }));

    expect(await screen.findByRole('heading', { name: 'Check your email' })).toBeInTheDocument();
    expect(screen.getByText('acme')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: REGISTERED.organization.portal_url })).toBeInTheDocument();
  });
});

describe('email verification', () => {
  it('only verifies after the button is pressed, and shows what the API answered', async () => {
    const tokens: unknown[] = [];
    server.use(
      http.post(apiUrl('/organizations/verify-email/'), async ({ request }) => {
        tokens.push(await request.json());
        return tokens.length === 1
          ? HttpResponse.json({ token: ['This verification link has expired.'] }, { status: 400 })
          : HttpResponse.json({ detail: 'Your email address has been verified.' });
      }),
    );
    const { user } = renderApp('/verify-email/abc123');

    await user.click(await screen.findByRole('button', { name: 'Verify my email' }));
    expect(await screen.findByText('This verification link has expired.')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Email verified' })).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Verify my email' }));
    expect(await screen.findByRole('heading', { name: 'Email verified' })).toBeInTheDocument();
    expect(screen.getByText('Your email address has been verified.')).toBeInTheDocument();
    expect(tokens).toEqual([{ token: 'abc123' }, { token: 'abc123' }]);
  });
});

describe('invitation acceptance', () => {
  it('creates a new account without sending any token', async () => {
    let request: { authorization: string | null; body: unknown } | null = null;
    server.use(
      http.post(apiUrl('/invitations/accept/'), async ({ request: incoming }) => {
        request = { authorization: incoming.headers.get('Authorization'), body: await incoming.json() };
        return HttpResponse.json(
          { message: 'Invitation accepted.', organization: REGISTERED.organization, role: 'AGENT' },
          { status: 201 },
        );
      }),
    );
    const { user } = renderApp('/accept-invitation/invite-token');

    await user.type(await screen.findByLabelText('First name'), 'Sam');
    await user.type(screen.getByLabelText('Last name'), 'Agent');
    await user.type(screen.getByLabelText('Password'), 'a-long-passphrase');
    await user.type(screen.getByLabelText('Confirm password'), 'a-long-passphrase');
    await user.click(screen.getByRole('button', { name: 'Create account and join' }));

    expect(await screen.findByRole('heading', { name: "You've joined Acme Support" })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Sign in to Acme Support' })).toHaveAttribute('href', '/app/login?workspace=acme');
    expect(request).toEqual({
      authorization: null,
      body: {
        token: 'invite-token',
        first_name: 'Sam',
        last_name: 'Agent',
        password: 'a-long-passphrase',
        confirm_password: 'a-long-passphrase',
      },
    });
  });

  it('says as soon as the page opens that a link can no longer be used', async () => {
    const checks: unknown[] = [];
    server.use(
      http.post(apiUrl('/invitations/check/'), async ({ request }) => {
        checks.push(await request.json());
        return HttpResponse.json({ token: ['This invitation has been revoked.'] }, { status: 400 });
      }),
    );
    renderApp('/accept-invitation/invite-token');

    expect(await screen.findByRole('heading', { name: "This invitation can't be used" })).toBeInTheDocument();
    expect(screen.getByText(/This invitation has been revoked\. Ask your company's admin/)).toBeInTheDocument();
    expect(screen.queryByLabelText('Password')).not.toBeInTheDocument();
    expect(checks).toEqual([{ token: 'invite-token' }]);
  });

  it('asks an existing account to sign in instead of creating a second one', async () => {
    server.use(
      http.post(apiUrl('/invitations/accept/'), () =>
        HttpResponse.json(
          {
            non_field_errors: [
              'An account already exists for this email address. Log in to accept the invitation.',
            ],
          },
          { status: 400 },
        ),
      ),
    );
    const { user } = renderApp('/accept-invitation/invite-token');

    await user.type(await screen.findByLabelText('First name'), 'Sam');
    await user.type(screen.getByLabelText('Last name'), 'Agent');
    await user.type(screen.getByLabelText('Password'), 'a-long-passphrase');
    await user.type(screen.getByLabelText('Confirm password'), 'a-long-passphrase');
    await user.click(screen.getByRole('button', { name: 'Create account and join' }));

    expect(await screen.findByRole('heading', { name: 'Sign in to accept' })).toBeInTheDocument();
    expect(screen.getByText(/Log in to accept the invitation/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Sign in and accept' })).toBeInTheDocument();
  });
});
