import { useQuery } from '@tanstack/react-query';

import { errorStatus } from '@/api/errors';
import { getSubscription, getUsage } from '@/api/organizations';
import type { TenantSubscription } from '@/api/types';
import { PageHeader } from '@/components/layout/PageHeader';
import { SubscriptionStatusBadge } from '@/components/SubscriptionStatusBadge';
import { PlanFeatures, UsageMeters } from '@/components/UsageMeters';
import { Alert } from '@/components/ui/Alert';
import { Card } from '@/components/ui/Card';
import { PageLoader, QueryError } from '@/components/ui/Feedback';
import { formatPrice, formatUtcDate } from '@/lib/format';
import { BILLING_CYCLE_LABELS } from '@/lib/labels';

import { useStaff } from './context';
import { staffKeys } from './queries';

export default function PlanUsagePage() {
  const { slug } = useStaff();
  const subscription = useQuery({
    queryKey: [...staffKeys.plan(slug), 'subscription'],
    // No subscription (404) is an answer, not an error: no plan limits apply then.
    queryFn: () =>
      getSubscription(slug).catch((error: unknown) => {
        if (errorStatus(error) === 404) return null;
        throw error;
      }),
  });
  const usage = useQuery({ queryKey: [...staffKeys.plan(slug), 'usage'], queryFn: () => getUsage(slug) });

  const header = <PageHeader title="Plan & usage" description="Your DeskFlow plan and how much of it this workspace uses." />;
  if (subscription.isPending || usage.isPending) {
    return (
      <>
        {header}
        <PageLoader />
      </>
    );
  }
  if (subscription.isError || usage.isError) {
    return (
      <>
        {header}
        <QueryError
          error={subscription.error ?? usage.error}
          onRetry={() => {
            void subscription.refetch();
            void usage.refetch();
          }}
        />
      </>
    );
  }

  const plan = subscription.data;
  const { staff_members, monthly_tickets, storage_bytes } = usage.data;
  const fullest = Math.max(
    0,
    ...[staff_members, monthly_tickets, storage_bytes].map(({ used, limit }) => (limit ? used / limit : 0)),
  );
  return (
    <>
      {header}
      {usage.data.allows_changes && fullest >= 0.8 && (
        <Alert
          tone="warning"
          className="mb-6"
          title={fullest >= 1 ? 'A plan limit has been reached' : 'Close to your plan’s limits'}
        >
          DeskFlow refuses new staff invitations, tickets or files beyond a limit. Contact DeskFlow to change your plan.
        </Alert>
      )}
      {!usage.data.allows_changes && (
        <Alert tone="warning" className="mb-6" title="This workspace is read-only">
          Its DeskFlow subscription has ended. Everything stays visible, but tickets, replies, files, categories, invitations
          and automation settings can't be added or changed until the subscription is renewed. Contact DeskFlow to renew it.
        </Alert>
      )}
      {!plan && (
        <Alert tone="info" className="mb-6">
          No plan has been assigned to this workspace, so no plan limits apply.
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Usage" description={plan ? 'Against your plan’s limits' : 'No limits apply'} className="lg:col-span-2">
          <UsageMeters usage={usage.data} />
        </Card>
        {plan && <PlanCard subscription={plan} />}
      </div>
      {plan && (
        <Card title="Included features" className="mt-6">
          <PlanFeatures features={usage.data.features} />
        </Card>
      )}
    </>
  );
}

function PlanCard({ subscription }: { subscription: TenantSubscription }) {
  const { plan } = subscription;
  const prices = [
    formatPrice(plan.monthly_price, plan.currency) && `${formatPrice(plan.monthly_price, plan.currency)} a month`,
    formatPrice(plan.annual_price, plan.currency) && `${formatPrice(plan.annual_price, plan.currency)} a year`,
  ].filter(Boolean);
  const dates: [string, string | null][] = [
    ['Trial ends', subscription.status === 'TRIAL' ? subscription.trial_ends_at : null],
    ['Grace period ends', subscription.status === 'PAST_DUE' ? subscription.grace_period_ends_at : null],
    [subscription.allows_changes ? 'Access ends' : 'Access ended', subscription.ended_at],
    ['Current period ends', subscription.ended_at ? null : subscription.current_period_end],
  ];

  return (
    <Card title={plan.name} description={plan.description || undefined}>
      <dl className="space-y-3 text-sm">
        <div>
          <dt className="text-slate-500">Status</dt>
          <dd className="mt-0.5">
            <SubscriptionStatusBadge status={subscription.status} />
          </dd>
        </div>
        <div>
          <dt className="text-slate-500">Billing</dt>
          <dd className="mt-0.5 text-slate-900">
            {BILLING_CYCLE_LABELS[subscription.billing_cycle]}
            {prices.length > 0 && ` · ${prices.join(' · ')}`}
          </dd>
        </div>
        {dates.map(
          ([label, value]) =>
            value && (
              <div key={label}>
                <dt className="text-slate-500">{label}</dt>
                <dd className="mt-0.5 text-slate-900">{formatUtcDate(value)} (UTC)</dd>
              </div>
            ),
        )}
      </dl>
      <p className="mt-4 text-xs text-slate-500">
        DeskFlow manages plans and billing. To change your plan or renew it, contact DeskFlow.
      </p>
    </Card>
  );
}
