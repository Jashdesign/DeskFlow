import { useQuery } from '@tanstack/react-query';
import { ArrowRight } from 'lucide-react';
import { Link } from 'react-router';

import { getPlatformDashboard } from '@/api/platform';
import { PageHeader } from '@/components/layout/PageHeader';
import { SubscriptionStatusBadge } from '@/components/SubscriptionStatusBadge';
import { Card } from '@/components/ui/Card';
import { EmptyState, PageLoader, QueryError } from '@/components/ui/Feedback';
import { SUBSCRIPTION_STATUSES } from '@/lib/labels';

import { AuditEntries } from './AuditEntries';
import { platformKeys, usePlatformPath } from './context';

const numberFormat = new Intl.NumberFormat();

export default function PlatformDashboardPage() {
  const path = usePlatformPath();
  const dashboard = useQuery({ queryKey: platformKeys.dashboard, queryFn: getPlatformDashboard });

  if (dashboard.isPending) return <PageLoader />;
  if (dashboard.isError) return <QueryError error={dashboard.error} onRetry={() => void dashboard.refetch()} />;
  const { organizations, users, tickets, subscriptions, plans, recent_activity } = dashboard.data;

  const tiles = [
    {
      label: 'Organizations',
      value: organizations.total,
      detail: `${numberFormat.format(organizations.active)} active · ${numberFormat.format(organizations.suspended)} suspended`,
      to: path('/organizations'),
    },
    {
      label: 'Without a subscription',
      value: organizations.without_subscription,
      detail: 'No plan limits apply to them',
      to: `${path('/organizations')}?subscription_status=NONE`,
    },
    { label: 'User accounts', value: users.total, detail: `${numberFormat.format(users.active)} active` },
    {
      label: 'Tickets',
      value: tickets.total,
      detail: `${numberFormat.format(tickets.created_this_month)} created this month (UTC)`,
    },
  ];

  return (
    <>
      <PageHeader title="Platform dashboard" description="Every organization on DeskFlow, at a glance." />

      <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-label="Platform totals">
        {tiles.map((tile) => {
          const body = (
            <>
              <span className="block text-sm text-slate-500">{tile.label}</span>
              <span className="mt-1 block text-2xl font-semibold text-slate-900">{numberFormat.format(tile.value)}</span>
              <span className="mt-1 block text-xs text-slate-500">{tile.detail}</span>
            </>
          );
          const tileClass = 'block h-full rounded-xl border border-slate-200 bg-surface p-5 shadow-sm';
          return (
            <li key={tile.label}>
              {tile.to ? (
                <Link to={tile.to} className={`${tileClass} transition-colors hover:border-brand-300`}>
                  {body}
                </Link>
              ) : (
                <div className={tileClass}>{body}</div>
              )}
            </li>
          );
        })}
      </ul>

      <div className="mt-8 grid gap-6 lg:grid-cols-3">
        <div className="space-y-6">
          <Card title="Subscriptions" description="By status" bodyClassName="p-0">
            <ul className="divide-y divide-slate-100">
              {SUBSCRIPTION_STATUSES.map((status) => (
                <li key={status}>
                  <Link
                    to={`${path('/subscriptions')}?status=${status}`}
                    className="flex items-center justify-between gap-3 px-5 py-2.5 hover:bg-slate-50"
                  >
                    <SubscriptionStatusBadge status={status} />
                    <span className="text-sm font-medium text-slate-900 tabular-nums">
                      {numberFormat.format(subscriptions[status.toLowerCase() as Lowercase<typeof status>])}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </Card>

          <Card title="Plans" description="Organizations on each plan" bodyClassName="p-0">
            {plans.length === 0 ? (
              <p className="px-5 py-4 text-sm text-slate-500">No plans yet.</p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {plans.map((plan) => (
                  <li key={plan.id}>
                    <Link
                      to={`${path('/organizations')}?plan=${plan.id}`}
                      className="flex items-center justify-between gap-3 px-5 py-2.5 hover:bg-slate-50"
                    >
                      <span className="min-w-0 truncate text-sm text-slate-800">{plan.name}</span>
                      <span className="text-sm font-medium text-slate-900 tabular-nums">
                        {numberFormat.format(plan.organizations)}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>

        <Card
          className="lg:col-span-2"
          title="Recent activity"
          actions={
            <Link
              to={path('/audit-logs')}
              className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"
            >
              Audit log <ArrowRight className="size-4" aria-hidden />
            </Link>
          }
          bodyClassName="p-0"
        >
          {recent_activity.length === 0 ? (
            <EmptyState title="No platform changes yet" description="Changes Platform Admins make are recorded here." />
          ) : (
            <AuditEntries entries={recent_activity} />
          )}
        </Card>
      </div>
    </>
  );
}
