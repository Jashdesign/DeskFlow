import { screen, waitFor } from '@testing-library/react';
import { HttpResponse, http } from 'msw';
import { describe, expect, it } from 'vitest';

import { getAccessToken, getRefreshToken } from '@/api/tokens';
import { adminUser, membership, paginated } from '@/test/fixtures';
import { joinOrganization, renderApp, signInAs } from '@/test/render';
import { apiUrl, server } from '@/test/server';

const tokens = { access: 'access-from-login', refresh: 'refresh-from-login' };

function emptyTicketLists() {
  server.use(http.get(apiUrl('/organizations/acme/tickets/'), () => HttpResponse.json(paginated([]))));
}

describe('staff sign-in', () => {
  it('signs in, checks the membership and returns to the page that was asked for', async () => {
    let loginAuthorization: string | null = 'not called';
    server.use(
      http.post(apiUrl('/auth/login/'), async ({ request }) => {
        loginAuthorization = request.headers.get('Authorization');
        const body = (await request.json()) as { email: string; password: string };
        return body.password === 'correct horse' ? HttpResponse.json(tokens) : HttpResponse.json({}, { status: 401 });
      }),
      http.get(apiUrl('/auth/me/'), () => HttpResponse.json(adminUser)),
      http.get(apiUrl('/organizations/acme/membership/'), ({ request }) =>
        request.headers.get('Authorization') === `Bearer ${tokens.access}`
          ? HttpResponse.json(membership('AGENT'))
          : HttpResponse.json({}, { status: 401 }),
      ),
      http.get(apiUrl('/organizations/acme/members/'), () => HttpResponse.json(paginated([]))),
      http.get(apiUrl('/organizations/acme/categories/'), () => HttpResponse.json(paginated([]))),
    );
    emptyTicketLists();
    const { user, router } = renderApp('/app/tickets');

    await user.type(await screen.findByLabelText('Workspace'), 'acme');
    await user.type(screen.getByLabelText('Email'), 'alex@acme.test');
    await user.type(screen.getByLabelText('Password'), 'correct horse');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));

    expect(await screen.findByRole('heading', { name: 'Tickets' })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/app/tickets');
    expect(loginAuthorization).toBeNull();
    // The access token stays in memory; only the refresh token is kept, and only for this tab.
    expect(getAccessToken()).toBe(tokens.access);
    expect(sessionStorage.getItem('deskflow.refresh')).toBe(tokens.refresh);
    expect(Object.values({ ...localStorage })).not.toContain(tokens.refresh);
    expect(Object.values({ ...localStorage })).not.toContain(tokens.access);
  });

  it("explains that a customer account can't use the staff app", async () => {
    server.use(
      http.post(apiUrl('/auth/login/'), () => HttpResponse.json(tokens)),
      http.get(apiUrl('/auth/me/'), () => HttpResponse.json(adminUser)),
      http.get(apiUrl('/organizations/acme/membership/'), () => HttpResponse.json(membership('CUSTOMER'))),
    );
    const { user, router } = renderApp('/app/login');

    await user.type(await screen.findByLabelText('Workspace'), 'acme');
    await user.type(screen.getByLabelText('Email'), 'casey@example.test');
    await user.type(screen.getByLabelText('Password'), 'secret-pass');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));

    expect(await screen.findByText(/This account is a customer of Acme Support, not a staff member/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Go to the support portal' })).toHaveAttribute('href', '/portal/acme/');
    expect(router.state.location.pathname).toBe('/app/login');
  });

  it('shows a clear message for wrong credentials and for unknown workspaces', async () => {
    server.use(
      http.post(apiUrl('/auth/login/'), async ({ request }) => {
        const body = (await request.json()) as { password: string };
        return body.password === 'right-password'
          ? HttpResponse.json(tokens)
          : HttpResponse.json({ detail: 'No active account found with the given credentials' }, { status: 401 });
      }),
      http.get(apiUrl('/auth/me/'), () => HttpResponse.json(adminUser)),
      http.get(apiUrl('/organizations/nowhere/membership/'), () =>
        HttpResponse.json({ detail: 'Organization not found.' }, { status: 404 }),
      ),
    );
    const { user } = renderApp('/app/login');

    await user.type(await screen.findByLabelText('Workspace'), 'nowhere');
    await user.type(screen.getByLabelText('Email'), 'alex@acme.test');
    await user.type(screen.getByLabelText('Password'), 'wrong-password');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText(/That email and password don't match an active account/)).toBeInTheDocument();

    await user.clear(screen.getByLabelText('Password'));
    await user.type(screen.getByLabelText('Password'), 'right-password');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText("We couldn't find an active workspace with that name.")).toBeInTheDocument();
  });

  it('restores the session of a reloaded tab from the stored refresh token', async () => {
    sessionStorage.setItem('deskflow.refresh', 'stored-refresh');
    let refreshCalls = 0;
    server.use(
      http.post(apiUrl('/auth/refresh/'), () => {
        refreshCalls += 1;
        return HttpResponse.json({ access: 'restored-access', refresh: 'rotated-refresh' });
      }),
      http.get(apiUrl('/auth/me/'), ({ request }) =>
        request.headers.get('Authorization') === 'Bearer restored-access'
          ? HttpResponse.json(adminUser)
          : HttpResponse.json({}, { status: 401 }),
      ),
    );
    joinOrganization('ADMIN');
    emptyTicketLists();
    renderApp('/app/dashboard');

    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument();
    expect(refreshCalls).toBe(1);
    expect(getRefreshToken()).toBe('rotated-refresh');
  });

  it('sends signed-out visitors to the sign-in page', async () => {
    const { router } = renderApp('/app/team');
    expect(await screen.findByRole('heading', { name: 'Sign in to DeskFlow' })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/app/login');
  });

  it('revokes the refresh token when signing out', async () => {
    signInAs();
    joinOrganization('ADMIN');
    emptyTicketLists();
    let logout: { authorization: string | null; body: unknown } | null = null;
    server.use(
      http.post(apiUrl('/auth/logout/'), async ({ request }) => {
        logout = { authorization: request.headers.get('Authorization'), body: await request.json() };
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user, router } = renderApp('/app/dashboard');

    await user.click(await screen.findByRole('button', { name: 'Account menu' }));
    await user.click(screen.getByRole('menuitem', { name: 'Sign out' }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/app/login'));
    expect(logout).toEqual({ authorization: 'Bearer test-access', body: { refresh: 'test-refresh' } });
    expect(getAccessToken()).toBeNull();
    expect(getRefreshToken()).toBeNull();
    expect(sessionStorage.getItem('deskflow.workspace')).toBeNull();
  });
});
