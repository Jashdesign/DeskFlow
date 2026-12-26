import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Layers, Plus } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router';

import { listPlans } from '@/api/platform';
import { PageHeader } from '@/components/layout/PageHeader';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { EmptyState, PageLoader, QueryError } from '@/components/ui/Feedback';
import { Pagination } from '@/components/ui/Pagination';
import { formatFileSize, formatLimit, formatPrice } from '@/lib/format';

import { PlanFormDialog } from './PlanFormDialog';
import { platformKeys, usePlatformPath } from './context';

export default function PlansPage() {
  const path = usePlatformPath();
  const navigate = useNavigate();
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const plans = useQuery({
    queryKey: [...platformKeys.plans, { page }],
    queryFn: () => listPlans(page),
    placeholderData: keepPreviousData,
  });

  return (
    <>
      <PageHeader
        title="Plans"
        description="What organizations may use. Limits are enforced by the API; prices are for reference only."
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus className="size-4" aria-hidden />
            New plan
          </Button>
        }
      />

      {plans.isPending ? (
        <PageLoader />
      ) : plans.isError ? (
        <QueryError error={plans.error} onRetry={() => void plans.refetch()} />
      ) : plans.data.results.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-surface">
          <EmptyState
            icon={Layers}
            title="No plans yet"
            description="Organizations without a subscription have no limits. Create a plan to set some."
          />
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-surface shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[52rem] text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-medium tracking-wide text-slate-500 uppercase">
                <tr>
                  <th scope="col" className="px-4 py-3">Plan</th>
                  <th scope="col" className="px-4 py-3">Price</th>
                  <th scope="col" className="px-4 py-3">Staff</th>
                  <th scope="col" className="px-4 py-3">Tickets a month</th>
                  <th scope="col" className="px-4 py-3">Storage</th>
                  <th scope="col" className="px-4 py-3 text-right">Organizations</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {plans.data.results.map((plan) => {
                  const prices = [
                    formatPrice(plan.monthly_price, plan.currency) && `${formatPrice(plan.monthly_price, plan.currency)} a month`,
                    formatPrice(plan.annual_price, plan.currency) && `${formatPrice(plan.annual_price, plan.currency)} a year`,
                  ].filter(Boolean);
                  return (
                    <tr key={plan.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap items-center gap-2">
                          <Link
                            to={path(`/plans/${plan.id}`)}
                            className="font-medium text-slate-900 hover:text-brand-700 hover:underline"
                          >
                            {plan.name}
                          </Link>
                          {plan.is_default && <Badge tone="brand">Default</Badge>}
                          {!plan.is_active && <Badge tone="gray">Inactive</Badge>}
                        </div>
                        <p className="text-xs text-slate-500">{plan.code}</p>
                      </td>
                      <td className="px-4 py-3 text-slate-700">{prices.length ? prices.join(' · ') : 'No price set'}</td>
                      <td className="px-4 py-3 text-slate-700">{formatLimit(plan.max_staff_members)}</td>
                      <td className="px-4 py-3 text-slate-700">{formatLimit(plan.max_monthly_tickets)}</td>
                      <td className="px-4 py-3 text-slate-700">{formatLimit(plan.max_storage_bytes, formatFileSize)}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{plan.subscription_count}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="border-t border-slate-100 px-4 py-3">
            <Pagination page={page} count={plans.data.count} noun={['plan', 'plans']} onPageChange={setPage} />
          </div>
        </div>
      )}

      <PlanFormDialog
        open={creating}
        onClose={() => setCreating(false)}
        onSaved={(plan) => void navigate(path(`/plans/${plan.id}`))}
      />
    </>
  );
}
