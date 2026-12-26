import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowRight, Pencil, Power, Star, StarOff, Trash2 } from 'lucide-react';
import { type ReactNode, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';

import { errorStatus, toApiError } from '@/api/errors';
import { deactivatePlan, deletePlan, getPlan, updatePlan } from '@/api/platform';
import type { Plan } from '@/api/types';
import { PageHeader } from '@/components/layout/PageHeader';
import { PlanFeatures } from '@/components/UsageMeters';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { ConfirmDialog } from '@/components/ui/Dialog';
import { PageLoader, QueryError } from '@/components/ui/Feedback';
import { useToast } from '@/components/ui/toast';
import { formatDate, formatFileSize, formatLimit, formatPrice } from '@/lib/format';

import { Breadcrumbs } from './Breadcrumbs';
import { PlanFormDialog } from './PlanFormDialog';
import { platformKeys, positiveInt, usePlatformPath } from './context';

type PlanAction = 'make-default' | 'clear-default' | 'activate' | 'deactivate' | 'delete';

function describe(action: PlanAction, plan: Plan) {
  switch (action) {
    case 'make-default':
      return {
        title: `Make ${plan.name} the default plan?`,
        confirm: 'Make default',
        description: 'Newly registered organizations get this plan. The current default plan stops being the default.',
      };
    case 'clear-default':
      return {
        title: `Stop giving ${plan.name} to new organizations?`,
        confirm: 'Clear default',
        description:
          'New organizations will register without a subscription, so no plan limits apply to them until you assign one.',
      };
    case 'activate':
      return { title: `Activate ${plan.name}?`, confirm: 'Activate', description: 'The plan can be assigned again.' };
    case 'deactivate':
      return {
        title: `Deactivate ${plan.name}?`,
        confirm: 'Deactivate',
        description: `It can no longer be assigned. The ${plan.subscription_count} organization(s) already on it keep it.`,
      };
    case 'delete':
      return {
        title: `Delete ${plan.name}?`,
        confirm: 'Delete plan',
        description: 'No organization has this plan, so none is affected. The deletion is recorded in the audit log.',
      };
  }
}

function perform(action: PlanAction, plan: Plan): Promise<unknown> {
  switch (action) {
    case 'make-default':
      return updatePlan(plan.id, { is_default: true });
    case 'clear-default':
      return updatePlan(plan.id, { is_default: false });
    case 'activate':
      return updatePlan(plan.id, { is_active: true });
    case 'deactivate':
      return deactivatePlan(plan.id);
    case 'delete':
      return deletePlan(plan.id);
  }
}

export default function PlanDetailPage() {
  const path = usePlatformPath();
  const planId = positiveInt(useParams().planId ?? null);
  const plan = useQuery({
    queryKey: platformKeys.plan(planId ?? 0),
    queryFn: () => getPlan(planId ?? 0),
    enabled: planId !== undefined,
  });
  if (planId === undefined || errorStatus(plan.error) === 404) {
    return (
      <>
        <PageHeader
          title="Plan not found"
          eyebrow={<Breadcrumbs items={[{ label: 'Plans', to: path('/plans') }, { label: 'Not found' }]} />}
        />
        <Card>
          <p className="text-sm text-slate-600">There is no plan with this ID. It may have been deleted.</p>
        </Card>
      </>
    );
  }
  if (plan.isPending) return <PageLoader />;
  if (plan.isError) return <QueryError error={plan.error} onRetry={() => void plan.refetch()} />;
  return <PlanDetail plan={plan.data} />;
}

function PlanDetail({ plan }: { plan: Plan }) {
  const path = usePlatformPath();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [action, setAction] = useState<PlanAction | null>(null);

  const mutation = useMutation({
    mutationFn: (next: PlanAction) => perform(next, plan),
    onSuccess: (_result, done) => {
      setAction(null);
      if (done === 'delete') {
        toast.success(`The ${plan.name} plan was deleted.`);
        // The deleted plan's own query must not refetch into a 404.
        queryClient.removeQueries({ queryKey: platformKeys.plan(plan.id) });
        void navigate(path('/plans'), { replace: true });
      } else {
        toast.success(`${plan.name} was updated.`);
      }
      void queryClient.invalidateQueries({ queryKey: platformKeys.all });
    },
  });

  function open(next: PlanAction) {
    mutation.reset();
    setAction(next);
  }

  const dialog = action && describe(action, plan);
  const monthly = formatPrice(plan.monthly_price, plan.currency);
  const yearly = formatPrice(plan.annual_price, plan.currency);

  return (
    <>
      <PageHeader
        eyebrow={<Breadcrumbs items={[{ label: 'Plans', to: path('/plans') }, { label: plan.name }]} />}
        title={plan.name}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <span>{plan.code}</span>
            {plan.is_default && <Badge tone="brand">Default for new organizations</Badge>}
            <Badge tone={plan.is_active ? 'green' : 'gray'}>{plan.is_active ? 'Active' : 'Inactive'}</Badge>
          </span>
        }
        actions={
          <Button variant="secondary" onClick={() => setEditing(true)}>
            <Pencil className="size-4" aria-hidden />
            Edit plan
          </Button>
        }
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card title="Terms" description={plan.description || undefined}>
            <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
              <Term label="Monthly price">{monthly ?? 'Not set'}</Term>
              <Term label="Yearly price">{yearly ?? 'Not set'}</Term>
              <Term label="Active staff members">{formatLimit(plan.max_staff_members)}</Term>
              <Term label="Tickets per month">{formatLimit(plan.max_monthly_tickets)}</Term>
              <Term label="File storage">{formatLimit(plan.max_storage_bytes, formatFileSize)}</Term>
              <Term label="Created">{formatDate(plan.created_at)}</Term>
            </dl>
            <p className="mt-4 text-xs text-slate-500">
              Prices are for reference only: DeskFlow takes no payments.
            </p>
          </Card>
          <Card title="Features">
            <PlanFeatures
              features={{ attachments: plan.attachments_enabled, automation: plan.automation_enabled, sla: plan.sla_enabled }}
            />
          </Card>
        </div>

        <div className="space-y-6">
          <Card title="Organizations">
            <p className="text-2xl font-semibold text-slate-900">{plan.subscription_count}</p>
            <p className="text-sm text-slate-500">with a subscription to this plan</p>
            {plan.subscription_count > 0 && (
              <Link
                to={`${path('/organizations')}?plan=${plan.id}`}
                className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"
              >
                View them <ArrowRight className="size-4" aria-hidden />
              </Link>
            )}
          </Card>

          <Card title="Availability">
            <div className="flex flex-col items-start gap-2">
              {plan.is_default ? (
                <Button variant="secondary" size="sm" onClick={() => open('clear-default')}>
                  <StarOff className="size-4" aria-hidden />
                  Clear default
                </Button>
              ) : (
                plan.is_active && (
                  <Button variant="secondary" size="sm" onClick={() => open('make-default')}>
                    <Star className="size-4" aria-hidden />
                    Make default
                  </Button>
                )
              )}
              {plan.is_active ? (
                !plan.is_default && (
                  <Button variant="secondary" size="sm" onClick={() => open('deactivate')}>
                    <Power className="size-4" aria-hidden />
                    Deactivate
                  </Button>
                )
              ) : (
                <Button variant="secondary" size="sm" onClick={() => open('activate')}>
                  <Power className="size-4" aria-hidden />
                  Activate
                </Button>
              )}
              {plan.subscription_count === 0 && !plan.is_default && (
                <Button variant="ghostDanger" size="sm" onClick={() => open('delete')}>
                  <Trash2 className="size-4" aria-hidden />
                  Delete plan
                </Button>
              )}
            </div>
            {plan.is_default && (
              <p className="mt-3 text-xs text-slate-500">The default plan can't be deactivated or deleted.</p>
            )}
            {plan.subscription_count > 0 && (
              <p className="mt-3 text-xs text-slate-500">Plans with subscriptions can be deactivated but not deleted.</p>
            )}
          </Card>
        </div>
      </div>

      <PlanFormDialog open={editing} onClose={() => setEditing(false)} plan={plan} />
      {action && dialog && (
        <ConfirmDialog
          open
          title={dialog.title}
          description={dialog.description}
          confirmLabel={dialog.confirm}
          danger={action === 'delete' || action === 'deactivate'}
          pending={mutation.isPending}
          error={mutation.isError ? toApiError(mutation.error).message : null}
          onConfirm={() => mutation.mutate(action)}
          onClose={() => setAction(null)}
        />
      )}
    </>
  );
}

function Term({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-slate-500">{label}</dt>
      <dd className="mt-0.5 font-medium text-slate-900">{children}</dd>
    </div>
  );
}
