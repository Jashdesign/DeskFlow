import { screen, waitFor, within } from '@testing-library/react';
import { HttpResponse, delay, http } from 'msw';
import { beforeEach, describe, expect, it } from 'vitest';

import type { AssignmentRule, Category, Employee, Invitation, TenantSubscription, Usage } from '@/api/types';
import { admin, agent, automationSettings, paginated } from '@/test/fixtures';
import { joinOrganization, renderApp, signInAs } from '@/test/render';
import { apiUrl, server } from '@/test/server';

const LAST_ADMIN = 'An organization must keep at least one active Company Admin.';
const CATEGORY_IN_USE = "This category is used by tickets and can't be deleted. Deactivate it instead.";

const employees: Employee[] = [
  { ...admin, role: 'ADMIN', is_active: true, created_at: '2026-01-05T09:00:00Z', updated_at: '2026-01-05T09:00:00Z' },
  { ...agent, role: 'AGENT', is_active: true, created_at: '2026-01-06T09:00:00Z', updated_at: '2026-01-06T09:00:00Z' },
];
const hardware: Category = { id: 3, name: 'Hardware', is_active: true, created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z' };
const endedStarter: TenantSubscription = {
  plan: {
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
    automation_enabled: false,
    sla_enabled: true,
  },
  status: 'EXPIRED',
  billing_cycle: 'MONTHLY',
  starts_at: '2026-10-01T00:00:00Z',
  current_period_start: '2026-11-01T00:00:00Z',
  current_period_end: '2026-12-01T00:00:00Z',
  trial_ends_at: null,
  grace_period_ends_at: null,
  cancel_at_period_end: false,
  ended_at: '2026-12-10T00:00:00Z',
  allows_changes: false,
};
const fullStaffUsage: Usage = {
  has_subscription: true,
  allows_changes: false,
  month_start: '2026-12-01T00:00:00Z',
  staff_members: { used: 5, limit: 5, pending_invitations: 0 },
  monthly_tickets: { used: 120, limit: 500 },
  storage_bytes: { used: 50 * 1024 * 1024, limit: 1024 ** 3 },
  features: { attachments: true, automation: false, sla: true },
};

beforeEach(() => {
  signInAs();
  server.use(
    http.get(apiUrl('/organizations/acme/members/'), () => HttpResponse.json(paginated(employees))),
    http.get(apiUrl('/organizations/acme/categories/'), () => HttpResponse.json(paginated([hardware]))),
    http.get(apiUrl('/organizations/acme/tickets/'), () => HttpResponse.json(paginated([]))),
  );
});

describe('Support Agents', () => {
  beforeEach(() => joinOrganization('AGENT'));

  it('see the team and categories without any management actions', async () => {
    const { user } = renderApp('/app/team');

    expect(await screen.findByText('sam@acme.test')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Invite employee' })).not.toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: 'Invitations' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Actions for/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Automation' })).not.toBeInTheDocument();

    await user.click(screen.getAllByRole('link', { name: 'Categories' })[0]);
    expect(await screen.findByText('Hardware')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'New category' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Delete Hardware' })).not.toBeInTheDocument();
    expect(screen.queryByRole('switch')).not.toBeInTheDocument();
  });

  it('are sent away from the automation settings', async () => {
    const { router } = renderApp('/app/settings/automation');
    await waitFor(() => expect(router.state.location.pathname).toBe('/app/dashboard'));
  });

  it("don't see the plan and usage page", async () => {
    const { router } = renderApp('/app/settings/plan-usage');
    await waitFor(() => expect(router.state.location.pathname).toBe('/app/dashboard'));
    expect(screen.queryByRole('link', { name: 'Plan & usage' })).not.toBeInTheDocument();
  });
});

describe('Company Admins', () => {
  beforeEach(() => joinOrganization('ADMIN'));

  it('invite employees and then see the pending invitation', async () => {
    const invitations: Invitation[] = [];
    let invited: unknown = null;
    server.use(
      http.post(apiUrl('/organizations/acme/invitations/'), async ({ request }) => {
        invited = await request.json();
        const invitation: Invitation = {
          id: 5,
          email: 'new.agent@acme.test',
          role: 'AGENT',
          status: 'PENDING',
          invited_by: 'alex@acme.test',
          expires_at: '2026-12-20T10:00:00Z',
          accepted_at: null,
          revoked_at: null,
          created_at: '2026-12-17T10:00:00Z',
          updated_at: '2026-12-17T10:00:00Z',
        };
        invitations.push(invitation);
        return HttpResponse.json(invitation, { status: 201 });
      }),
      http.get(apiUrl('/organizations/acme/invitations/'), () => HttpResponse.json(paginated(invitations))),
    );
    const { user } = renderApp('/app/team');

    await user.click(await screen.findByRole('button', { name: 'Invite employee' }));
    const dialog = await screen.findByRole('dialog', { name: 'Invite an employee' });
    await user.type(within(dialog).getByLabelText('Email address'), 'new.agent@acme.test');
    await user.click(within(dialog).getByRole('button', { name: 'Send invitation' }));

    expect(await screen.findByText('Invitation sent to new.agent@acme.test.')).toBeInTheDocument();
    expect(invited).toEqual({ email: 'new.agent@acme.test', role: 'AGENT' });
    expect(screen.getByRole('tab', { name: 'Invitations' })).toHaveAttribute('aria-selected', 'true');
    const revoke = await screen.findByRole('button', { name: 'Revoke the invitation for new.agent@acme.test' });
    expect(within(revoke.closest('li') as HTMLElement).getByText('Pending')).toBeInTheDocument();
  });

  it('see why the last Company Admin cannot be deactivated', async () => {
    server.use(
      http.post(apiUrl('/organizations/acme/members/10/deactivate/'), () =>
        HttpResponse.json({ non_field_errors: [LAST_ADMIN] }, { status: 400 }),
      ),
    );
    const { user } = renderApp('/app/team');

    await user.click(await screen.findByRole('button', { name: 'Actions for Alex Admin' }));
    await user.click(screen.getByRole('menuitem', { name: 'Deactivate' }));
    const dialog = await screen.findByRole('dialog', { name: 'Deactivate your own access?' });
    await user.click(within(dialog).getByRole('button', { name: 'Deactivate' }));

    expect(await within(dialog).findByText(LAST_ADMIN)).toBeInTheDocument();
  });

  it("see the API's reason when a category can't be deleted", async () => {
    server.use(
      http.delete(apiUrl('/organizations/acme/categories/3/'), () =>
        HttpResponse.json({ non_field_errors: [CATEGORY_IN_USE] }, { status: 400 }),
      ),
    );
    const { user } = renderApp('/app/categories');

    await user.click(await screen.findByRole('button', { name: 'Delete Hardware' }));
    const dialog = await screen.findByRole('dialog', { name: 'Delete Hardware?' });
    await user.click(within(dialog).getByRole('button', { name: 'Delete category' }));

    expect(await within(dialog).findByText(CATEGORY_IN_USE)).toBeInTheDocument();
  });

  it('change automation settings within the allowed ranges', async () => {
    const patches: unknown[] = [];
    server.use(
      http.get(apiUrl('/organizations/acme/automation/settings/'), () => HttpResponse.json(automationSettings)),
      http.patch(apiUrl('/organizations/acme/automation/settings/'), async ({ request }) => {
        const changes = (await request.json()) as object;
        patches.push(changes);
        return HttpResponse.json({ ...automationSettings, ...changes });
      }),
      http.get(apiUrl('/organizations/acme/automation/assignment-rules/'), () => HttpResponse.json(paginated([]))),
    );
    const { user } = renderApp('/app/settings/automation');

    expect(await screen.findByText(/Business hours, weekends and holidays are not taken into account/)).toBeInTheDocument();
    expect(await screen.findByRole('switch', { name: 'Close resolved tickets automatically' })).toHaveAttribute(
      'aria-checked',
      'false',
    );

    const firstResponse = screen.getByLabelText('First response within (minutes)');
    const resolution = screen.getByLabelText('Resolution within (minutes)');
    await user.clear(firstResponse);
    await user.type(firstResponse, '10');
    await user.click(screen.getByRole('button', { name: 'Save settings' }));
    expect(await screen.findByText('Use at least 15 minutes.')).toBeInTheDocument();

    await user.clear(firstResponse);
    await user.type(firstResponse, '60');
    await user.clear(resolution);
    await user.type(resolution, '30');
    await user.click(screen.getByRole('button', { name: 'Save settings' }));
    expect(await screen.findByText("Can't be shorter than the first-response target.")).toBeInTheDocument();
    expect(patches).toHaveLength(0);

    await user.clear(resolution);
    await user.type(resolution, '2880');
    await user.click(screen.getByRole('switch', { name: 'Close resolved tickets automatically' }));
    await user.click(screen.getByRole('button', { name: 'Save settings' }));

    expect(await screen.findByText('Automation settings saved.')).toBeInTheDocument();
    expect(patches[0]).toMatchObject({ first_response_sla_minutes: 60, resolution_sla_minutes: 2880, auto_close_enabled: true });
  });

  it('edit an assignment rule starting from its current values, even while the lists are still loading', async () => {
    const rule: AssignmentRule = {
      id: 5,
      category: { id: 3, name: 'Hardware' },
      assignee: agent,
      is_active: true,
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    };
    const patches: unknown[] = [];
    server.use(
      http.get(apiUrl('/organizations/acme/automation/settings/'), () => HttpResponse.json(automationSettings)),
      http.get(apiUrl('/organizations/acme/automation/assignment-rules/'), () => HttpResponse.json(paginated([rule]))),
      http.get(apiUrl('/organizations/acme/categories/'), async () => {
        await delay(100);
        return HttpResponse.json(paginated([hardware]));
      }),
      http.get(apiUrl('/organizations/acme/members/'), async () => {
        await delay(100);
        return HttpResponse.json(paginated(employees));
      }),
      http.patch(apiUrl('/organizations/acme/automation/assignment-rules/5/'), async ({ request }) => {
        patches.push(await request.json());
        return HttpResponse.json({ ...rule, assignee: admin });
      }),
    );
    const { user } = renderApp('/app/settings/automation');

    await user.click(await screen.findByRole('button', { name: 'Edit the rule for Hardware' }));

    const dialog = await screen.findByRole('dialog', { name: 'Edit assignment rule' });
    expect(await within(dialog).findByLabelText('Category')).toHaveValue('3');
    expect(within(dialog).getByLabelText('Assign new tickets to')).toHaveValue('11');
    await user.selectOptions(within(dialog).getByLabelText('Assign new tickets to'), '10');
    await user.click(within(dialog).getByRole('button', { name: 'Save rule' }));

    expect(await screen.findByText('Assignment rule updated.')).toBeInTheDocument();
    expect(patches).toEqual([{ assignee: 10 }]);
  });

  it("see their plan, usage against its limits and that an ended subscription makes the workspace read-only", async () => {
    server.use(
      http.get(apiUrl('/organizations/acme/subscription/'), () => HttpResponse.json(endedStarter)),
      http.get(apiUrl('/organizations/acme/usage/'), () => HttpResponse.json(fullStaffUsage)),
    );
    const { user } = renderApp('/app/dashboard');

    await user.click(await screen.findByRole('link', { name: 'Plan & usage' }));
    expect(await screen.findByText('This workspace is read-only')).toBeInTheDocument();
    expect(screen.queryByText('A plan limit has been reached')).not.toBeInTheDocument();
    expect(screen.getByText('5 of 5')).toBeInTheDocument();
    expect(screen.getByText('Limit reached')).toBeInTheDocument();
    expect(screen.getByText('120 of 500')).toBeInTheDocument();
    expect(screen.getByText('50.0 MB of 1.0 GB')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Starter' })).toBeInTheDocument();
    expect(screen.getByText(/Automation: assignment rules/)).toHaveTextContent('not included');
  });

  it('are told when the workspace has reached a plan limit', async () => {
    server.use(
      http.get(apiUrl('/organizations/acme/subscription/'), () =>
        HttpResponse.json({ ...endedStarter, status: 'ACTIVE', ended_at: null, allows_changes: true }),
      ),
      http.get(apiUrl('/organizations/acme/usage/'), () => HttpResponse.json({ ...fullStaffUsage, allows_changes: true })),
    );
    renderApp('/app/settings/plan-usage');

    expect(await screen.findByText('A plan limit has been reached')).toBeInTheDocument();
    expect(screen.getByText(/refuses new staff invitations, tickets or files beyond a limit/)).toBeInTheDocument();
    expect(screen.queryByText('This workspace is read-only')).not.toBeInTheDocument();
  });

  it('see that no limits apply while no plan is assigned', async () => {
    server.use(
      http.get(apiUrl('/organizations/acme/subscription/'), () =>
        HttpResponse.json({ detail: 'No plan has been assigned to this organization, so no plan limits apply.' }, { status: 404 }),
      ),
      http.get(apiUrl('/organizations/acme/usage/'), () =>
        HttpResponse.json({
          has_subscription: false,
          allows_changes: true,
          month_start: '2026-12-01T00:00:00Z',
          staff_members: { used: 2, limit: null, pending_invitations: 0 },
          monthly_tickets: { used: 7, limit: null },
          storage_bytes: { used: 0, limit: null },
          features: { attachments: true, automation: true, sla: true },
        } satisfies Usage),
      ),
    );
    renderApp('/app/settings/plan-usage');

    expect(await screen.findByText('No plan has been assigned to this workspace, so no plan limits apply.')).toBeInTheDocument();
    expect(screen.getByText('2 used · unlimited')).toBeInTheDocument();
    expect(screen.queryByText('This workspace is read-only')).not.toBeInTheDocument();
  });
});
