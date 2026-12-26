import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { HttpResponse, http } from 'msw';
import { beforeEach, describe, expect, it } from 'vitest';

import { getRefreshToken } from '@/api/tokens';
import type {
  AuditLogEntry,
  CurrentUser,
  Plan,
  PlatformDashboard,
  PlatformOrganization,
  PlatformOrganizationDetail,
  Subscription,
} from '@/api/types';
import { adminUser, paginated } from '@/test/fixtures';
import { renderApp, signInAs } from '@/test/render';
import { apiUrl, server } from '@/test/server';

import { NOT_PLATFORM_ADMIN } from './context';

const root: CurrentUser = {
  id: 90,
  email: 'root@deskflow.test',
  first_name: 'Robin',
  last_name: 'Root',
  is_active: true,
  date_joined: '2026-01-01T00:00:00Z',
};
const tokens = { access: 'platform-access', refresh: 'platform-refresh' };
const refused = () => HttpResponse.json({ detail: 'Only DeskFlow platform administrators can do this.' }, { status: 403 });
const acme = { id: 5, name: 'Acme Support', slug: 'acme', is_active: true };
const inTwentyDays = new Date(Date.now() + 20 * 24 * 3600 * 1000).toISOString();

const dashboard: PlatformDashboard = {
  month_start: '2026-12-01T00:00:00Z',
  organizations: { total: 17, active: 15, suspended: 2, without_subscription: 4 },
  users: { total: 240, active: 231 },
  tickets: { total: 893, created_this_month: 112 },
  subscriptions: { trial: 3, active: 8, past_due: 1, cancelled: 1, expired: 0 },
  plans: [{ id: 1, name: 'Starter', code: 'starter', organizations: 9 }],
  recent_activity: [],
};

function plan(overrides: Partial<Plan> = {}): Plan {
  return {
    id: 1,
    name: 'Starter',
    code: 'starter',
    description: '',
    monthly_price: null,
    annual_price: null,
    currency: '',
    max_staff_members: 5,
    max_monthly_tickets: 500,
    max_storage_bytes: 1024 ** 3,
    attachments_enabled: true,
    automation_enabled: true,
    sla_enabled: true,
    is_active: true,
    is_default: true,
    subscription_count: 9,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    ...overrides,
  };
}

function subscription(overrides: Partial<Subscription> = {}): Subscription {
  return {
    id: 3,
    organization: acme,
    plan: { id: 1, name: 'Starter', code: 'starter', is_active: true },
    status: 'ACTIVE',
    billing_cycle: 'MONTHLY',
    starts_at: '2026-11-18T09:00:00Z',
    current_period_start: '2026-12-18T09:00:00Z',
    current_period_end: inTwentyDays,
    trial_ends_at: null,
    grace_period_ends_at: null,
    cancel_at_period_end: false,
    ended_at: null,
    allows_changes: true,
    created_at: '2026-11-18T09:00:00Z',
    updated_at: '2026-12-18T09:00:00Z',
    ...overrides,
  };
}

function listedOrganization(overrides: Partial<PlatformOrganization> = {}): PlatformOrganization {
  return {
    ...acme,
    email: 'support@acme.test',
    created_at: '2026-01-05T09:00:00Z',
    active_staff_count: 4,
    customer_count: 40,
    ticket_count: 300,
    plan: { id: 1, name: 'Starter', code: 'starter', is_active: true },
    subscription_status: 'ACTIVE',
    ...overrides,
  };
}

function organizationDetail(overrides: Partial<PlatformOrganizationDetail> = {}): PlatformOrganizationDetail {
  return {
    ...acme,
    email: 'support@acme.test',
    contact_number: '',
    website: '',
    portal_url: 'http://acme.deskflow.test/',
    created_at: '2026-01-05T09:00:00Z',
    updated_at: '2026-01-05T09:00:00Z',
    subscription: subscription(),
    members: { admins: 1, agents: 3, customers: 40, inactive: 2 },
    tickets: { total: 300, open: 12, resolved: 30, closed: 258, created_this_month: 120 },
    usage: {
      has_subscription: true,
      allows_changes: true,
      month_start: '2026-12-01T00:00:00Z',
      staff_members: { used: 4, limit: 5, pending_invitations: 1 },
      monthly_tickets: { used: 120, limit: 500 },
      storage_bytes: { used: 50 * 1024 * 1024, limit: 1024 ** 3 },
      features: { attachments: true, automation: true, sla: false },
    },
    recent_activity: [],
    ...overrides,
  };
}

describe('platform sign-in', () => {
  it('sends signed-out visitors to the platform sign-in page', async () => {
    const { router } = renderApp('/platform/organizations');

    expect(await screen.findByRole('heading', { name: 'Platform administration' })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/platform/login');
  });

  it('signs a Platform Admin in and shows the dashboard numbers from the API', async () => {
    let dashboardAuthorization: string | null = null;
    server.use(
      http.post(apiUrl('/auth/login/'), () => HttpResponse.json(tokens)),
      http.get(apiUrl('/auth/me/'), () => HttpResponse.json(root)),
      http.get(apiUrl('/platform/dashboard/'), ({ request }) => {
        dashboardAuthorization = request.headers.get('Authorization');
        return HttpResponse.json(dashboard);
      }),
    );
    const { user, router } = renderApp('/platform/login');

    await user.type(await screen.findByLabelText('Email'), 'root@deskflow.test');
    await user.type(screen.getByLabelText('Password'), 'correct horse');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));

    expect(await screen.findByRole('heading', { name: 'Platform dashboard' })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/platform/dashboard');
    expect(dashboardAuthorization).toBe(`Bearer ${tokens.access}`);
    const totals = screen.getByRole('list', { name: 'Platform totals' });
    expect(within(totals).getByText('17')).toBeInTheDocument();
    expect(within(totals).getByText('15 active · 2 suspended')).toBeInTheDocument();
    expect(within(totals).getByText('893')).toBeInTheDocument();
    expect(within(totals).getByText('112 created this month (UTC)')).toBeInTheDocument();
  });

  it("refuses an account that isn't a Platform Admin and doesn't keep its session", async () => {
    let revoked = false;
    server.use(
      http.post(apiUrl('/auth/login/'), () => HttpResponse.json(tokens)),
      http.get(apiUrl('/auth/me/'), () => HttpResponse.json(adminUser)),
      http.get(apiUrl('/platform/dashboard/'), refused),
      http.post(apiUrl('/auth/logout/'), () => {
        revoked = true;
        return HttpResponse.json({ detail: 'Signed out.' });
      }),
    );
    const { user, router } = renderApp('/platform/login');

    await user.type(await screen.findByLabelText('Email'), 'alex@acme.test');
    await user.type(screen.getByLabelText('Password'), 'correct horse');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));

    expect(await screen.findByText(NOT_PLATFORM_ADMIN)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/platform/login');
    expect(revoked).toBe(true);
    expect(getRefreshToken()).toBeNull();
    expect(screen.getByLabelText('Email')).toBeInTheDocument();
  });

  it('sends a signed-in staff member back to sign-in with a notice, without signing them out', async () => {
    signInAs(adminUser);
    server.use(http.get(apiUrl('/platform/dashboard/'), refused));
    const { router } = renderApp('/platform/organizations');

    expect(await screen.findByText(NOT_PLATFORM_ADMIN)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/platform/login');
    expect(screen.getByText('alex@acme.test')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Use a different account' })).toBeInTheDocument();
    expect(getRefreshToken()).toBe('test-refresh');
  });

  it('serves the same pages at the root of the admin host', async () => {
    signInAs(root);
    server.use(http.get(apiUrl('/platform/dashboard/'), () => HttpResponse.json(dashboard)));
    const { router } = renderApp('/', { site: { kind: 'platform', rootDomain: 'deskflow.test' } });

    expect(await screen.findByRole('heading', { name: 'Platform dashboard' })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe('/dashboard');
    expect(screen.getByRole('link', { name: 'Plans' })).toHaveAttribute('href', '/plans');
  });
});

describe('Platform Admins', () => {
  beforeEach(() => {
    signInAs(root);
    server.use(
      http.get(apiUrl('/platform/dashboard/'), () => HttpResponse.json(dashboard)),
      http.get(apiUrl('/platform/plans/'), () => HttpResponse.json(paginated([plan()]))),
    );
  });

  it('suspend an organization after confirming, and see it suspended', async () => {
    let suspensions = 0;
    server.use(
      http.get(apiUrl('/platform/organizations/5/'), () =>
        HttpResponse.json(organizationDetail({ is_active: suspensions === 0 })),
      ),
      http.get(apiUrl('/platform/organizations/5/members/'), () => HttpResponse.json(paginated([]))),
      http.post(apiUrl('/platform/organizations/5/suspend/'), () => {
        suspensions += 1;
        return HttpResponse.json({
          detail: 'Acme Support is now suspended.',
          changed: true,
          organization: { ...acme, is_active: false },
        });
      }),
    );
    const { user } = renderApp('/platform/organizations/5');

    expect(await screen.findByText('4 of 5')).toBeInTheDocument();
    expect(screen.getByText('1 pending invitation also counts when inviting.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Suspend organization' }));
    const dialog = await screen.findByRole('dialog', { name: 'Suspend Acme Support?' });
    await user.click(within(dialog).getByRole('button', { name: 'Suspend' }));

    expect(await screen.findByText('Acme Support is now suspended.')).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Reactivate organization' })).toBeInTheDocument();
    expect(suspensions).toBe(1);
  });

  it('list organizations, with search, filters and pages kept in the address', async () => {
    const requests: URLSearchParams[] = [];
    let suspensions = 0;
    server.use(
      http.get(apiUrl('/platform/organizations/'), ({ request }) => {
        const params = new URL(request.url).searchParams;
        requests.push(params);
        return HttpResponse.json(params.get('search') === 'nobody' ? paginated([]) : paginated([listedOrganization()], 21));
      }),
      http.post(apiUrl('/platform/organizations/5/suspend/'), () => {
        suspensions += 1;
        return HttpResponse.json({ detail: 'Acme Support is now suspended.' });
      }),
    );
    const { user, router } = renderApp('/platform/organizations');

    const row = await screen.findByRole('row', { name: /Acme Support/ });
    expect(within(row).getByText('acme')).toBeInTheDocument();
    expect(within(row).getByText('support@acme.test')).toBeInTheDocument();
    expect(within(row).getByText('Starter')).toBeInTheDocument();
    expect(within(row).getByText('300')).toBeInTheDocument();

    await user.click(within(row).getByRole('button', { name: 'Suspend Acme Support' }));
    const dialog = await screen.findByRole('dialog', { name: 'Suspend Acme Support?' });
    expect(within(dialog).getByText('Its accounts, tickets and files are all kept.')).toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Suspend Acme Support?' })).not.toBeInTheDocument());
    expect(suspensions).toBe(0);

    await user.click(screen.getByRole('button', { name: 'Next' }));
    await waitFor(() => expect(requests.at(-1)?.get('page')).toBe('2'));

    await user.selectOptions(screen.getByLabelText('Status'), 'suspended');
    await waitFor(() => expect(requests.at(-1)?.get('is_active')).toBe('false'));
    expect(requests.at(-1)?.get('page')).toBe('1');

    await user.selectOptions(screen.getByLabelText('Plan'), await screen.findByRole('option', { name: 'Starter' }));
    await waitFor(() => expect(requests.at(-1)?.get('plan')).toBe('1'));

    await user.type(screen.getByLabelText('Search organizations'), 'nobody');
    expect(await screen.findByText('No organizations match these filters')).toBeInTheDocument();
    expect(requests.at(-1)?.get('search')).toBe('nobody');
    expect(requests.at(-1)?.get('is_active')).toBe('false');
    expect(router.state.location.search).toBe('?status=suspended&plan=1&search=nobody');
  });

  it("see an error when the organizations can't be loaded, and load them again", async () => {
    let failing = true;
    server.use(
      http.get(apiUrl('/platform/organizations/'), () =>
        failing ? new HttpResponse(null, { status: 500 }) : HttpResponse.json(paginated([listedOrganization()])),
      ),
    );
    const { user } = renderApp('/platform/organizations');

    // Server errors are retried twice, with a pause, before the page shows the error.
    expect(
      await screen.findByText('Something went wrong on our side. Please try again in a moment.', undefined, { timeout: 10_000 }),
    ).toBeInTheDocument();
    failing = false;
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('link', { name: 'Acme Support' })).toBeInTheDocument();
  });

  it('create a plan, with limits converted for the API and its validation errors shown', async () => {
    let attempts = 0;
    let created: Record<string, unknown> | null = null;
    server.use(
      http.post(apiUrl('/platform/plans/'), async ({ request }) => {
        attempts += 1;
        const body = (await request.json()) as Record<string, unknown>;
        if (attempts === 1) return HttpResponse.json({ code: ['A plan with this code already exists.'] }, { status: 400 });
        created = body;
        return HttpResponse.json(plan({ ...body, id: 7, subscription_count: 0 }), { status: 201 });
      }),
      http.get(apiUrl('/platform/plans/7/'), () =>
        HttpResponse.json(plan({ ...created, id: 7, subscription_count: 0 })),
      ),
    );
    const { user, router } = renderApp('/platform/plans');

    await user.click(await screen.findByRole('button', { name: 'New plan' }));
    const dialog = await screen.findByRole('dialog', { name: 'New plan' });
    await user.type(within(dialog).getByLabelText('Name'), 'Team');
    await user.type(within(dialog).getByLabelText('Code'), 'starter');
    await user.type(within(dialog).getByLabelText('Monthly price'), '49');
    await user.click(within(dialog).getByRole('button', { name: 'Create plan' }));
    expect(await within(dialog).findByText('Enter the currency of the prices.')).toBeInTheDocument();

    await user.type(within(dialog).getByLabelText('Currency'), 'usd');
    await user.type(within(dialog).getByLabelText('Active staff members'), '10');
    await user.type(within(dialog).getByLabelText('Tickets per month'), '0');
    await user.type(within(dialog).getByLabelText('File storage (MB)'), '512');
    await user.click(within(dialog).getByRole('switch', { name: 'Automation' }));
    await user.click(within(dialog).getByRole('button', { name: 'Create plan' }));
    expect(await within(dialog).findByText('A plan with this code already exists.')).toBeInTheDocument();

    await user.clear(within(dialog).getByLabelText('Code'));
    await user.type(within(dialog).getByLabelText('Code'), 'team');
    await user.click(within(dialog).getByRole('button', { name: 'Create plan' }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/platform/plans/7'));
    expect(created).toEqual({
      name: 'Team',
      code: 'team',
      description: '',
      monthly_price: '49',
      annual_price: null,
      currency: 'USD',
      max_staff_members: 10,
      max_monthly_tickets: 0,
      max_storage_bytes: 512 * 1024 * 1024,
      attachments_enabled: true,
      automation_enabled: false,
      sla_enabled: true,
      is_active: true,
      is_default: false,
    });
    expect(await screen.findByRole('heading', { name: 'Team' })).toBeInTheDocument();
  });

  it('edit a plan, sending only what changed, and make it the default after confirming', async () => {
    let team = plan({ id: 2, name: 'Team', code: 'team', monthly_price: '49.00', currency: 'USD', is_default: false, subscription_count: 0 });
    const patches: Partial<Plan>[] = [];
    server.use(
      http.get(apiUrl('/platform/plans/2/'), () => HttpResponse.json(team)),
      http.patch(apiUrl('/platform/plans/2/'), async ({ request }) => {
        const changes = (await request.json()) as Partial<Plan>;
        patches.push(changes);
        team = { ...team, ...changes };
        return HttpResponse.json(team);
      }),
    );
    const { user } = renderApp('/platform/plans/2');

    await user.click(await screen.findByRole('button', { name: 'Edit plan' }));
    const form = await screen.findByRole('dialog', { name: 'Edit Team' });
    expect(within(form).getByLabelText('Monthly price')).toHaveValue('49.00');
    await user.clear(within(form).getByLabelText('Tickets per month'));
    await user.type(within(form).getByLabelText('Tickets per month'), '1000');
    await user.click(within(form).getByRole('switch', { name: 'SLA' }));
    await user.click(within(form).getByRole('button', { name: 'Save changes' }));

    expect(await screen.findByText('Team was saved.')).toBeInTheDocument();
    expect(patches).toEqual([{ max_monthly_tickets: 1000, sla_enabled: false }]);

    await user.click(screen.getByRole('button', { name: 'Make default' }));
    const confirm = await screen.findByRole('dialog', { name: 'Make Team the default plan?' });
    expect(patches).toHaveLength(1);
    await user.click(within(confirm).getByRole('button', { name: 'Make default' }));

    expect(await screen.findByText('Team was updated.')).toBeInTheDocument();
    expect(patches[1]).toEqual({ is_default: true });
    expect(await screen.findByText('Default for new organizations')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Deactivate' })).not.toBeInTheDocument();
  });

  it('delete a plan that no organization uses, after confirming', async () => {
    const legacy = plan({ id: 4, name: 'Legacy', code: 'legacy', is_active: false, is_default: false, subscription_count: 0 });
    let deleted = false;
    server.use(
      http.get(apiUrl('/platform/plans/4/'), () =>
        deleted ? HttpResponse.json({ detail: 'Not found.' }, { status: 404 }) : HttpResponse.json(legacy),
      ),
      http.delete(apiUrl('/platform/plans/4/'), () => {
        deleted = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user, router } = renderApp('/platform/plans/4');

    await user.click(await screen.findByRole('button', { name: 'Delete plan' }));
    const dialog = await screen.findByRole('dialog', { name: 'Delete Legacy?' });
    expect(deleted).toBe(false);
    await user.click(within(dialog).getByRole('button', { name: 'Delete plan' }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/platform/plans'));
    expect(deleted).toBe(true);
    expect(await screen.findByText('The Legacy plan was deleted.')).toBeInTheDocument();
  });

  it('assign a trial subscription to an organization that has none', async () => {
    const globex = { id: 8, name: 'Globex', slug: 'globex', is_active: true };
    const trial = subscription({
      id: 11,
      organization: globex,
      status: 'TRIAL',
      current_period_start: null,
      current_period_end: null,
      trial_ends_at: '2027-01-15T23:59:59Z',
    });
    const candidateRequests: URLSearchParams[] = [];
    let assignment: unknown = null;
    server.use(
      http.get(apiUrl('/platform/subscriptions/'), () => HttpResponse.json(paginated([subscription()]))),
      http.get(apiUrl('/platform/organizations/'), ({ request }) => {
        candidateRequests.push(new URL(request.url).searchParams);
        return HttpResponse.json(paginated([listedOrganization({ ...globex, plan: null, subscription_status: null })]));
      }),
      http.post(apiUrl('/platform/subscriptions/'), async ({ request }) => {
        assignment = await request.json();
        return HttpResponse.json(trial, { status: 201 });
      }),
      http.get(apiUrl('/platform/subscriptions/11/'), () => HttpResponse.json(trial)),
    );
    const { user, router } = renderApp('/platform/subscriptions');

    expect(await screen.findByRole('link', { name: 'Acme Support' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Assign subscription' }));
    const dialog = await screen.findByRole('dialog', { name: 'Assign a subscription' });
    await user.click(within(dialog).getByRole('button', { name: 'Assign plan' }));
    expect(await within(dialog).findByText('Choose an organization.')).toBeInTheDocument();
    expect(within(dialog).getByText('Choose a plan.')).toBeInTheDocument();

    await user.selectOptions(
      within(dialog).getByLabelText('Organization'),
      await within(dialog).findByRole('option', { name: 'Globex (globex)' }),
    );
    expect(candidateRequests[0]?.get('subscription_status')).toBe('NONE');
    await user.selectOptions(within(dialog).getByLabelText('Plan'), await within(dialog).findByRole('option', { name: 'Starter' }));
    await user.selectOptions(within(dialog).getByLabelText('Status'), 'TRIAL');
    await user.click(within(dialog).getByRole('button', { name: 'Assign plan' }));
    expect(await within(dialog).findByText('Choose the last day of the trial.')).toBeInTheDocument();

    await user.type(within(dialog).getByLabelText('Last day of the trial (UTC)'), '2027-01-15');
    await user.click(within(dialog).getByRole('button', { name: 'Assign plan' }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/platform/subscriptions/11'));
    expect(assignment).toEqual({
      organization: 8,
      plan: 1,
      status: 'TRIAL',
      billing_cycle: 'MONTHLY',
      trial_ends_at: '2027-01-15T23:59:59Z',
    });
    expect(await screen.findByText('Globex is now on the Starter plan.')).toBeInTheDocument();
  });

  it('cancel a subscription at the end of its billing period', async () => {
    let current = subscription();
    let cancellation: unknown = null;
    server.use(
      http.get(apiUrl('/platform/subscriptions/3/'), () => HttpResponse.json(current)),
      http.post(apiUrl('/platform/subscriptions/3/cancel/'), async ({ request }) => {
        cancellation = await request.json();
        current = { ...current, status: 'CANCELLED', cancel_at_period_end: true, ended_at: current.current_period_end };
        return HttpResponse.json(current);
      }),
    );
    const { user } = renderApp('/platform/subscriptions/3');

    await user.click(await screen.findByRole('button', { name: 'Cancel at period end' }));
    const dialog = await screen.findByRole('dialog', { name: 'Cancel at the end of the billing period?' });
    await user.click(within(dialog).getByRole('button', { name: 'Cancel at period end' }));

    expect(await screen.findByText('The subscription will end with its billing period.')).toBeInTheDocument();
    expect(cancellation).toEqual({ at_period_end: true });
    expect(await screen.findByText('Access ends')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Cancel at period end' })).not.toBeInTheDocument();
  });

  it('filter the audit log by action, keeping the organization from the link', async () => {
    const entry: AuditLogEntry = {
      id: 1,
      action: 'ORGANIZATION_SUSPENDED',
      target_type: 'ORGANIZATION',
      target_id: 5,
      target_name: null,
      actor: { id: 90, email: 'root@deskflow.test', first_name: 'Robin', last_name: 'Root' },
      organization: { ...acme, is_active: false },
      previous_values: { is_active: true },
      new_values: { is_active: false },
      created_at: '2026-12-17T10:00:00Z',
    };
    const requests: URLSearchParams[] = [];
    server.use(
      http.get(apiUrl('/platform/audit-logs/'), ({ request }) => {
        requests.push(new URL(request.url).searchParams);
        return HttpResponse.json(paginated([entry]));
      }),
    );
    const { user } = renderApp('/platform/audit-logs?organization=5');

    expect(await screen.findByText('By Robin Root (root@deskflow.test)')).toBeInTheDocument();
    expect(screen.getByText('Acme Support', { selector: 'strong' })).toBeInTheDocument();
    expect(requests.at(-1)?.get('organization')).toBe('5');

    await user.selectOptions(screen.getByLabelText('Action'), 'ORGANIZATION_SUSPENDED');
    await waitFor(() => expect(requests.at(-1)?.get('action')).toBe('ORGANIZATION_SUSPENDED'));
    expect(requests.at(-1)?.get('organization')).toBe('5');
    expect(screen.getByText('Active', { selector: 'dt' })).toBeInTheDocument();
  });

  it('name plans and show readable values in the audit log, and point out reversed dates without asking the API', async () => {
    const entry: AuditLogEntry = {
      id: 2,
      action: 'PLAN_UPDATED',
      target_type: 'PLAN',
      target_id: 4,
      target_name: 'Starter',
      actor: { id: 90, email: 'root@deskflow.test', first_name: 'Robin', last_name: 'Root' },
      organization: null,
      previous_values: { max_storage_bytes: null },
      new_values: { max_storage_bytes: 1024 * 1024 },
      created_at: '2026-12-17T10:00:00Z',
    };
    let requests = 0;
    server.use(
      http.get(apiUrl('/platform/audit-logs/'), () => {
        requests += 1;
        return HttpResponse.json(paginated([entry]));
      }),
    );
    renderApp('/platform/audit-logs');

    expect(await screen.findByRole('link', { name: 'Starter' })).toHaveAttribute('href', '/platform/plans/4');
    expect(screen.getByText('File storage', { selector: 'dt' })).toBeInTheDocument();
    expect(screen.getByText('Unlimited')).toBeInTheDocument();
    expect(screen.getByText(/1\.0 MB/)).toBeInTheDocument();
    expect(screen.getByText('1 entry')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('From (UTC)'), { target: { value: '2026-12-21' } });
    await waitFor(() => expect(requests).toBe(2));
    fireEvent.change(screen.getByLabelText('To (UTC)'), { target: { value: '2026-12-20' } });

    expect(await screen.findByText('Choose a day on or after the From date.')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Check the dates' })).toBeInTheDocument();
    expect(requests).toBe(2);
  });
});
