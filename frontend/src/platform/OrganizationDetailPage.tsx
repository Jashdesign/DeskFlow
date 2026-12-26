import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { ArrowRight, Ban, Power, Users } from 'lucide-react';
import { type ReactNode, useState } from 'react';
import { Link, useParams } from 'react-router';

import { errorStatus } from '@/api/errors';
import { getOrganization, listOrganizationMembers } from '@/api/platform';
import type { MembershipRole, PlatformOrganizationDetail } from '@/api/types';
import { PageHeader } from '@/components/layout/PageHeader';
import { SubscriptionStatusBadge } from '@/components/SubscriptionStatusBadge';
import { PlanFeatures, UsageMeters } from '@/components/UsageMeters';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { EmptyState, PageLoader, QueryError } from '@/components/ui/Feedback';
import { SelectField } from '@/components/ui/Field';
import { Pagination } from '@/components/ui/Pagination';
import { SearchInput } from '@/components/ui/SearchInput';
import { formatDate, formatUtcDate, fullName } from '@/lib/format';
import { BILLING_CYCLE_LABELS, ROLE_LABELS } from '@/lib/labels';

import { AssignSubscriptionDialog } from './AssignSubscriptionDialog';
import { AuditEntries } from './AuditEntries';
import { Breadcrumbs } from './Breadcrumbs';
import { OrganizationStatusDialog } from './OrganizationStatusDialog';
import { platformKeys, positiveInt, usePlatformPath } from './context';

export default function OrganizationDetailPage() {
  const path = usePlatformPath();
  const organizationId = positiveInt(useParams().organizationId ?? null);
  const organization = useQuery({
    queryKey: platformKeys.organization(organizationId ?? 0),
    queryFn: () => getOrganization(organizationId ?? 0),
    enabled: organizationId !== undefined,
  });

  if (organizationId === undefined || errorStatus(organization.error) === 404) {
    return (
      <>
        <PageHeader
          title="Organization not found"
          eyebrow={<Breadcrumbs items={[{ label: 'Organizations', to: path('/organizations') }, { label: 'Not found' }]} />}
        />
        <Card>
          <p className="text-sm text-slate-600">There is no organization with this ID.</p>
        </Card>
      </>
    );
  }
  if (organization.isPending) return <PageLoader />;
  if (organization.isError) return <QueryError error={organization.error} onRetry={() => void organization.refetch()} />;
  return <OrganizationDetail organization={organization.data} />;
}

function OrganizationDetail({ organization }: { organization: PlatformOrganizationDetail }) {
  const path = usePlatformPath();
  const [confirming, setConfirming] = useState(false);
  const [assigning, setAssigning] = useState(false);
  const { subscription, members, tickets, usage } = organization;

  return (
    <>
      <PageHeader
        eyebrow={
          <Breadcrumbs items={[{ label: 'Organizations', to: path('/organizations') }, { label: organization.name }]} />
        }
        title={organization.name}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <span>Workspace {organization.slug}</span>
            <Badge tone={organization.is_active ? 'green' : 'red'}>{organization.is_active ? 'Active' : 'Suspended'}</Badge>
          </span>
        }
        actions={
          <Button variant={organization.is_active ? 'danger' : 'primary'} onClick={() => setConfirming(true)}>
            {organization.is_active ? <Ban className="size-4" aria-hidden /> : <Power className="size-4" aria-hidden />}
            {organization.is_active ? 'Suspend organization' : 'Reactivate organization'}
          </Button>
        }
      />

      {!organization.is_active && (
        <p className="mb-6 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900">
          This organization is suspended: its staff app and customer portal answer as if it doesn't exist. All of its data is
          kept, and reactivating it restores access.
        </p>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card
            title="Subscription"
            actions={
              subscription && (
                <Link
                  to={path(`/subscriptions/${subscription.id}`)}
                  className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"
                >
                  Manage subscription <ArrowRight className="size-4" aria-hidden />
                </Link>
              )
            }
          >
            {subscription ? (
              <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
                <Detail label="Plan">
                  <Link to={path(`/plans/${subscription.plan.id}`)} className="font-medium text-brand-700 hover:underline">
                    {subscription.plan.name}
                  </Link>
                </Detail>
                <Detail label="Status">
                  <SubscriptionStatusBadge status={subscription.status} />
                  {!subscription.allows_changes && <span className="ml-2 text-red-700">Read-only</span>}
                </Detail>
                <Detail label="Billing cycle">{BILLING_CYCLE_LABELS[subscription.billing_cycle]}</Detail>
                <Detail label="Current period (UTC)">
                  {subscription.current_period_start && subscription.current_period_end
                    ? `${formatUtcDate(subscription.current_period_start)} – ${formatUtcDate(subscription.current_period_end)}`
                    : 'None'}
                </Detail>
              </dl>
            ) : (
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-slate-600">No subscription, so no plan limits apply to this organization.</p>
                <Button variant="secondary" onClick={() => setAssigning(true)}>
                  Assign a plan
                </Button>
              </div>
            )}
          </Card>

          <Card title="Usage" description={usage.has_subscription ? 'Against the plan’s limits' : 'No limits apply'}>
            <UsageMeters usage={usage} />
            {usage.has_subscription && (
              <div className="mt-5 border-t border-slate-100 pt-4">
                <PlanFeatures features={usage.features} />
              </div>
            )}
          </Card>

          <MembersCard organizationId={organization.id} />

          <Card
            title="Recent activity"
            actions={
              <Link
                to={`${path('/audit-logs')}?organization=${organization.id}`}
                className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"
              >
                Full history <ArrowRight className="size-4" aria-hidden />
              </Link>
            }
            bodyClassName="p-0"
          >
            {organization.recent_activity.length === 0 ? (
              <p className="px-5 py-4 text-sm text-slate-500">No platform changes recorded for this organization yet.</p>
            ) : (
              <AuditEntries entries={organization.recent_activity} />
            )}
          </Card>
        </div>

        <div className="space-y-6">
          <Card title="Profile">
            <dl className="space-y-3 text-sm">
              <Detail label="Email">{organization.email}</Detail>
              <Detail label="Contact number">{organization.contact_number || '—'}</Detail>
              <Detail label="Website">
                {organization.website ? (
                  <a href={organization.website} target="_blank" rel="noreferrer" className="break-all text-brand-700 hover:underline">
                    {organization.website}
                  </a>
                ) : (
                  '—'
                )}
              </Detail>
              <Detail label="Customer portal">
                <a href={organization.portal_url} target="_blank" rel="noreferrer" className="break-all text-brand-700 hover:underline">
                  {organization.portal_url}
                </a>
              </Detail>
              <Detail label="Registered">{formatDate(organization.created_at)}</Detail>
            </dl>
          </Card>

          <Card title="People">
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <Detail label="Company Admins">{members.admins}</Detail>
              <Detail label="Support Agents">{members.agents}</Detail>
              <Detail label="Customers">{members.customers}</Detail>
              <Detail label="Deactivated">{members.inactive}</Detail>
            </dl>
          </Card>

          <Card title="Tickets">
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <Detail label="Total">{tickets.total}</Detail>
              <Detail label="This month (UTC)">{tickets.created_this_month}</Detail>
              <Detail label="Open">{tickets.open}</Detail>
              <Detail label="Resolved">{tickets.resolved}</Detail>
              <Detail label="Closed">{tickets.closed}</Detail>
            </dl>
          </Card>
        </div>
      </div>

      <OrganizationStatusDialog organization={confirming ? organization : null} onClose={() => setConfirming(false)} />
      <AssignSubscriptionDialog open={assigning} onClose={() => setAssigning(false)} organization={organization} />
    </>
  );
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-slate-500">{label}</dt>
      <dd className="mt-0.5 text-slate-900">{children}</dd>
    </div>
  );
}

const ROLES: MembershipRole[] = ['ADMIN', 'AGENT', 'CUSTOMER'];

function MembersCard({ organizationId }: { organizationId: number }) {
  const [search, setSearch] = useState('');
  const [role, setRole] = useState<MembershipRole | ''>('');
  const [page, setPage] = useState(1);
  const filters = { search: search.trim() || undefined, role: role || undefined, page };
  const membersQuery = useQuery({
    queryKey: [...platformKeys.members(organizationId), filters],
    queryFn: () => listOrganizationMembers(organizationId, filters),
    placeholderData: keepPreviousData,
  });

  return (
    <Card title="Members" description="Read-only. Each organization manages its own team." bodyClassName="p-0">
      <div className="grid gap-3 border-b border-slate-100 px-5 py-4 sm:grid-cols-3">
        <SearchInput
          className="sm:col-span-2"
          label="Search members"
          placeholder="Name or email"
          value={search}
          onSearch={(value) => {
            setSearch(value);
            setPage(1);
          }}
        />
        <SelectField
          label="Role"
          hideLabel
          value={role}
          onChange={(event) => {
            setRole(event.target.value as MembershipRole | '');
            setPage(1);
          }}
        >
          <option value="">All roles</option>
          {ROLES.map((option) => (
            <option key={option} value={option}>
              {ROLE_LABELS[option]}
            </option>
          ))}
        </SelectField>
      </div>
      {membersQuery.isPending ? (
        <PageLoader />
      ) : membersQuery.isError ? (
        <div className="p-5">
          <QueryError error={membersQuery.error} onRetry={() => void membersQuery.refetch()} />
        </div>
      ) : membersQuery.data.results.length === 0 ? (
        <EmptyState icon={Users} title={filters.search || role ? 'No members match these filters' : 'No members yet'} />
      ) : (
        <>
          <ul className="divide-y divide-slate-100">
            {membersQuery.data.results.map((member) => (
              <li key={member.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3">
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-slate-900">{fullName(member)}</p>
                  <p className="truncate text-sm text-slate-500">{member.email}</p>
                </div>
                <Badge tone={member.role === 'ADMIN' ? 'violet' : member.role === 'AGENT' ? 'blue' : 'gray'}>
                  {ROLE_LABELS[member.role]}
                </Badge>
                {!member.is_active && <Badge tone="gray">Deactivated</Badge>}
                {!member.account_is_active && <Badge tone="amber">Account not active</Badge>}
                <p className="hidden w-32 text-sm text-slate-500 md:block">Joined {formatDate(member.joined_at)}</p>
              </li>
            ))}
          </ul>
          <div className="border-t border-slate-100 px-5 py-3">
            <Pagination page={page} count={membersQuery.data.count} noun={['member', 'members']} onPageChange={setPage} />
          </div>
        </>
      )}
    </Card>
  );
}
