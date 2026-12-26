import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { CalendarClock, Plus } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router';

import { type SubscriptionFilters, listSubscriptions } from '@/api/platform';
import type { BillingCycle, Subscription, SubscriptionStatus } from '@/api/types';
import { PageHeader } from '@/components/layout/PageHeader';
import { SubscriptionStatusBadge } from '@/components/SubscriptionStatusBadge';
import { Button } from '@/components/ui/Button';
import { EmptyState, PageLoader, QueryError } from '@/components/ui/Feedback';
import { SelectField } from '@/components/ui/Field';
import { Pagination } from '@/components/ui/Pagination';
import { SearchInput } from '@/components/ui/SearchInput';
import { formatUtcDate } from '@/lib/format';
import { BILLING_CYCLES, BILLING_CYCLE_LABELS, SUBSCRIPTION_STATUSES, SUBSCRIPTION_STATUS_LABELS } from '@/lib/labels';

import { AssignSubscriptionDialog } from './AssignSubscriptionDialog';
import { platformKeys, positiveInt, useAllPlans, usePlatformPath, useUrlFilters } from './context';

function readFilters(params: URLSearchParams): SubscriptionFilters {
  const status = params.get('status') as SubscriptionStatus | null;
  const cycle = params.get('billing_cycle') as BillingCycle | null;
  return {
    search: params.get('search')?.trim() || undefined,
    status: status && SUBSCRIPTION_STATUSES.includes(status) ? status : undefined,
    plan: positiveInt(params.get('plan')),
    billing_cycle: cycle && BILLING_CYCLES.includes(cycle) ? cycle : undefined,
    page: positiveInt(params.get('page')) ?? 1,
  };
}

/** The date that matters most for the subscription's status. */
function keyDate(subscription: Subscription) {
  const { status, ended_at, trial_ends_at, grace_period_ends_at, current_period_end } = subscription;
  if (ended_at) return `${subscription.allows_changes ? 'Ends' : 'Ended'} ${formatUtcDate(ended_at)}`;
  if (status === 'TRIAL' && trial_ends_at) return `Trial ends ${formatUtcDate(trial_ends_at)}`;
  if (status === 'PAST_DUE' && grace_period_ends_at) return `Grace period ends ${formatUtcDate(grace_period_ends_at)}`;
  if (current_period_end) return `Period ends ${formatUtcDate(current_period_end)}`;
  return 'No end date';
}

export default function SubscriptionsPage() {
  const path = usePlatformPath();
  const navigate = useNavigate();
  const [params, update] = useUrlFilters();
  const [assigning, setAssigning] = useState(false);
  const filters = readFilters(params);
  const plans = useAllPlans();
  const subscriptions = useQuery({
    queryKey: [...platformKeys.subscriptions, filters],
    queryFn: () => listSubscriptions(filters),
    placeholderData: keepPreviousData,
  });
  const filtered = ['search', 'status', 'plan', 'billing_cycle'].some((key) => params.get(key));

  return (
    <>
      <PageHeader
        title="Subscriptions"
        description="Which plan each organization is on. Subscriptions are managed by hand here: DeskFlow doesn't process payments yet. Dates are in UTC."
        actions={
          <Button onClick={() => setAssigning(true)}>
            <Plus className="size-4" aria-hidden />
            Assign subscription
          </Button>
        }
      />

      <div className="mb-4 grid gap-3 rounded-xl border border-slate-200 bg-surface p-4 shadow-sm sm:grid-cols-2 lg:grid-cols-4">
        <SearchInput
          label="Search subscriptions"
          placeholder="Organization name or workspace"
          value={params.get('search') ?? ''}
          onSearch={(search) => update({ search })}
        />
        <SelectField
          label="Status"
          hideLabel
          value={filters.status ?? ''}
          onChange={(event) => update({ status: event.target.value })}
        >
          <option value="">All statuses</option>
          {SUBSCRIPTION_STATUSES.map((status) => (
            <option key={status} value={status}>
              {SUBSCRIPTION_STATUS_LABELS[status]}
            </option>
          ))}
        </SelectField>
        <SelectField label="Plan" hideLabel value={filters.plan ?? ''} onChange={(event) => update({ plan: event.target.value })}>
          <option value="">All plans</option>
          {plans.data?.map((plan) => (
            <option key={plan.id} value={plan.id}>
              {plan.name}
            </option>
          ))}
        </SelectField>
        <SelectField
          label="Billing cycle"
          hideLabel
          value={filters.billing_cycle ?? ''}
          onChange={(event) => update({ billing_cycle: event.target.value })}
        >
          <option value="">All billing cycles</option>
          {BILLING_CYCLES.map((cycle) => (
            <option key={cycle} value={cycle}>
              {BILLING_CYCLE_LABELS[cycle]}
            </option>
          ))}
        </SelectField>
      </div>

      {subscriptions.isPending ? (
        <PageLoader />
      ) : subscriptions.isError ? (
        <QueryError error={subscriptions.error} onRetry={() => void subscriptions.refetch()} />
      ) : subscriptions.data.results.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-surface">
          <EmptyState icon={CalendarClock} title={filtered ? 'No subscriptions match these filters' : 'No subscriptions yet'} />
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-surface shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[48rem] text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium tracking-wide text-slate-500 uppercase">
                <tr>
                  <th scope="col" className="px-4 py-3">Organization</th>
                  <th scope="col" className="px-4 py-3">Plan</th>
                  <th scope="col" className="px-4 py-3">Status</th>
                  <th scope="col" className="px-4 py-3">Billing</th>
                  <th scope="col" className="px-4 py-3">Next date (UTC)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {subscriptions.data.results.map((subscription) => (
                  <tr key={subscription.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <Link
                        to={path(`/subscriptions/${subscription.id}`)}
                        className="font-medium text-slate-900 hover:text-brand-700 hover:underline"
                      >
                        {subscription.organization.name}
                      </Link>
                      <p className="text-xs text-slate-500">{subscription.organization.slug}</p>
                    </td>
                    <td className="px-4 py-3 text-slate-700">{subscription.plan.name}</td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <SubscriptionStatusBadge status={subscription.status} />
                        {subscription.cancel_at_period_end && subscription.allows_changes && (
                          <span className="text-xs text-slate-500">ends with its period</span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-slate-700">{BILLING_CYCLE_LABELS[subscription.billing_cycle]}</td>
                    <td className="px-4 py-3 whitespace-nowrap text-slate-700">{keyDate(subscription)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t border-slate-100 px-4 py-3">
            <Pagination
              page={filters.page ?? 1}
              count={subscriptions.data.count}
              noun={['subscription', 'subscriptions']}
              onPageChange={(page) => update({ page: page > 1 ? String(page) : '' })}
            />
          </div>
        </div>
      )}

      <AssignSubscriptionDialog
        open={assigning}
        onClose={() => setAssigning(false)}
        onAssigned={(subscription) => void navigate(path(`/subscriptions/${subscription.id}`))}
      />
    </>
  );
}
