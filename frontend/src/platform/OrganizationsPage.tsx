import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Building2 } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';

import { type OrganizationFilters, listOrganizations } from '@/api/platform';
import type { PlatformOrganization, SubscriptionStatus } from '@/api/types';
import { PageHeader } from '@/components/layout/PageHeader';
import { SubscriptionStatusBadge } from '@/components/SubscriptionStatusBadge';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { EmptyState, PageLoader, QueryError } from '@/components/ui/Feedback';
import { SelectField } from '@/components/ui/Field';
import { Pagination } from '@/components/ui/Pagination';
import { SearchInput } from '@/components/ui/SearchInput';
import { formatDate } from '@/lib/format';
import { SUBSCRIPTION_STATUSES, SUBSCRIPTION_STATUS_LABELS } from '@/lib/labels';

import { OrganizationStatusDialog } from './OrganizationStatusDialog';
import { platformKeys, positiveInt, useAllPlans, usePlatformPath, useUrlFilters } from './context';

const ORDERINGS = { '-created_at': 'Newest first', created_at: 'Oldest first', name: 'Name, A to Z', '-name': 'Name, Z to A' };
type Ordering = keyof typeof ORDERINGS;

function readFilters(params: URLSearchParams): OrganizationFilters {
  const status = params.get('status');
  const subscription = params.get('subscription_status') as SubscriptionStatus | 'NONE' | null;
  const ordering = params.get('ordering') as Ordering | null;
  return {
    search: params.get('search')?.trim() || undefined,
    is_active: status === 'active' ? true : status === 'suspended' ? false : undefined,
    plan: positiveInt(params.get('plan')),
    subscription_status:
      subscription && (subscription === 'NONE' || SUBSCRIPTION_STATUSES.includes(subscription)) ? subscription : undefined,
    ordering: ordering && ordering in ORDERINGS ? ordering : undefined,
    page: positiveInt(params.get('page')) ?? 1,
  };
}

export default function OrganizationsPage() {
  const path = usePlatformPath();
  const [params, update] = useUrlFilters();
  const filters = readFilters(params);
  const plans = useAllPlans();
  const [changing, setChanging] = useState<PlatformOrganization | null>(null);
  const organizations = useQuery({
    queryKey: [...platformKeys.organizations, filters],
    queryFn: () => listOrganizations(filters),
    placeholderData: keepPreviousData,
  });
  const filtered = ['search', 'status', 'plan', 'subscription_status'].some((key) => params.get(key));

  return (
    <>
      <PageHeader title="Organizations" description="Every company registered on DeskFlow." />

      <div className="mb-4 grid gap-3 rounded-xl border border-slate-200 bg-surface p-4 shadow-sm sm:grid-cols-2 lg:grid-cols-5">
        <SearchInput
          className="sm:col-span-2 lg:col-span-1"
          label="Search organizations"
          placeholder="Name, workspace or email"
          value={params.get('search') ?? ''}
          onSearch={(search) => update({ search })}
        />
        <SelectField
          label="Status"
          hideLabel
          value={params.get('status') ?? ''}
          onChange={(event) => update({ status: event.target.value })}
        >
          <option value="">Active and suspended</option>
          <option value="active">Active</option>
          <option value="suspended">Suspended</option>
        </SelectField>
        <SelectField
          label="Plan"
          hideLabel
          value={filters.plan ?? ''}
          onChange={(event) => update({ plan: event.target.value })}
        >
          <option value="">All plans</option>
          {plans.data?.map((plan) => (
            <option key={plan.id} value={plan.id}>
              {plan.name}
            </option>
          ))}
        </SelectField>
        <SelectField
          label="Subscription"
          hideLabel
          value={filters.subscription_status ?? ''}
          onChange={(event) => update({ subscription_status: event.target.value })}
        >
          <option value="">Any subscription</option>
          {SUBSCRIPTION_STATUSES.map((status) => (
            <option key={status} value={status}>
              {SUBSCRIPTION_STATUS_LABELS[status]}
            </option>
          ))}
          <option value="NONE">No subscription</option>
        </SelectField>
        <SelectField
          label="Order"
          hideLabel
          value={filters.ordering ?? '-created_at'}
          onChange={(event) => update({ ordering: event.target.value === '-created_at' ? '' : event.target.value })}
        >
          {Object.entries(ORDERINGS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SelectField>
      </div>

      {organizations.isPending ? (
        <PageLoader />
      ) : organizations.isError ? (
        <QueryError error={organizations.error} onRetry={() => void organizations.refetch()} />
      ) : organizations.data.results.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-surface">
          <EmptyState
            icon={Building2}
            title={filtered ? 'No organizations match these filters' : 'No organizations yet'}
            description={filtered ? undefined : 'Companies appear here once they register.'}
          />
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-surface shadow-sm">
          {/* relative: the visually hidden "Actions" label is positioned absolutely and must stay inside the scroll box. */}
          <div className="relative overflow-x-auto">
            <table className="w-full min-w-[64rem] text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium tracking-wide text-slate-500 uppercase">
                <tr>
                  <th scope="col" className="px-3 py-3">Organization</th>
                  <th scope="col" className="px-3 py-3">Workspace</th>
                  <th scope="col" className="px-3 py-3">Email</th>
                  <th scope="col" className="px-3 py-3">Plan</th>
                  <th scope="col" className="px-3 py-3 text-right">Staff</th>
                  <th scope="col" className="px-3 py-3 text-right">Customers</th>
                  <th scope="col" className="px-3 py-3 text-right">Tickets</th>
                  <th scope="col" className="px-3 py-3">Registered</th>
                  <th scope="col" className="px-3 py-3">Status</th>
                  <th scope="col" className="px-3 py-3">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {organizations.data.results.map((organization) => (
                  <tr key={organization.id} className="hover:bg-slate-50">
                    <td className="px-3 py-3">
                      <Link
                        to={path(`/organizations/${organization.id}`)}
                        className="font-medium text-slate-900 hover:text-brand-700 hover:underline"
                      >
                        {organization.name}
                      </Link>
                    </td>
                    <td className="px-3 py-3 text-slate-600">{organization.slug}</td>
                    <td className="max-w-56 truncate px-3 py-3 text-slate-600" title={organization.email}>
                      {organization.email}
                    </td>
                    <td className="px-3 py-3">
                      {organization.plan && organization.subscription_status ? (
                        <div className="flex flex-col items-start gap-1">
                          <span className="text-slate-800">{organization.plan.name}</span>
                          <SubscriptionStatusBadge status={organization.subscription_status} />
                        </div>
                      ) : (
                        <span className="text-slate-500">No subscription</span>
                      )}
                    </td>
                    <td className="px-3 py-3 text-right tabular-nums">{organization.active_staff_count}</td>
                    <td className="px-3 py-3 text-right tabular-nums">{organization.customer_count}</td>
                    <td className="px-3 py-3 text-right tabular-nums">{organization.ticket_count}</td>
                    <td className="px-3 py-3 whitespace-nowrap text-slate-600">{formatDate(organization.created_at)}</td>
                    <td className="px-3 py-3">
                      <Badge tone={organization.is_active ? 'green' : 'red'}>
                        {organization.is_active ? 'Active' : 'Suspended'}
                      </Badge>
                    </td>
                    <td className="px-3 py-3 text-right">
                      <Button
                        variant={organization.is_active ? 'ghostDanger' : 'ghost'}
                        size="sm"
                        onClick={() => setChanging(organization)}
                        aria-label={`${organization.is_active ? 'Suspend' : 'Reactivate'} ${organization.name}`}
                      >
                        {organization.is_active ? 'Suspend' : 'Reactivate'}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t border-slate-100 px-4 py-3">
            <Pagination
              page={filters.page ?? 1}
              count={organizations.data.count}
              noun={['organization', 'organizations']}
              onPageChange={(page) => update({ page: page > 1 ? String(page) : '' })}
            />
          </div>
        </div>
      )}

      <OrganizationStatusDialog organization={changing} onClose={() => setChanging(null)} />
    </>
  );
}
