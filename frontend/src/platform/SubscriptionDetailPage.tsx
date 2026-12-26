import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowRight, Pencil } from 'lucide-react';
import { type ReactNode, useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, useParams } from 'react-router';
import { z } from 'zod';

import { errorStatus, toApiError } from '@/api/errors';
import {
  type SubscriptionChanges,
  cancelSubscription,
  getSubscription,
  renewSubscription,
  updateSubscription,
} from '@/api/platform';
import type { Subscription } from '@/api/types';
import { PageHeader } from '@/components/layout/PageHeader';
import { SubscriptionStatusBadge } from '@/components/SubscriptionStatusBadge';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { ConfirmDialog, Dialog } from '@/components/ui/Dialog';
import { PageLoader, QueryError } from '@/components/ui/Feedback';
import { SelectField, TextField } from '@/components/ui/Field';
import { useToast } from '@/components/ui/toast';
import { applyApiErrors } from '@/lib/forms';
import { formatUtcDate } from '@/lib/format';
import { BILLING_CYCLES, BILLING_CYCLE_LABELS } from '@/lib/labels';

import { Breadcrumbs } from './Breadcrumbs';
import { endOfUtcDay, platformKeys, positiveInt, startOfUtcDay, useAllPlans, usePlatformPath, utcDay } from './context';

type StatusAction = { kind: 'renew' | 'activate' | 'expire' } | { kind: 'cancel'; atPeriodEnd: boolean };

const date = (iso: string | null) => (iso ? formatUtcDate(iso) : '—');

function periodRunning(subscription: Subscription) {
  return Boolean(subscription.current_period_end && new Date(subscription.current_period_end) > new Date());
}

function describe(action: StatusAction, subscription: Subscription) {
  const name = subscription.organization.name;
  const readOnly = `${name} becomes read-only until the subscription is renewed. Its data is kept.`;
  switch (action.kind) {
    case 'renew': {
      let description = 'Access comes back now with a new billing period. The plan must still be active.';
      if (subscription.status === 'TRIAL') {
        description = 'The trial ends now and the subscription becomes active with a new billing period.';
      } else if (subscription.allows_changes && periodRunning(subscription)) {
        const cycle = subscription.billing_cycle === 'YEARLY' ? 'year' : 'month';
        description = `The current billing period is extended by one ${cycle} past ${date(subscription.current_period_end)}.`;
        if (subscription.cancel_at_period_end) description += ' The planned cancellation is undone.';
      }
      if (subscription.billing_cycle === 'NONE') description = 'The subscription becomes active, with no end date.';
      return { title: 'Renew this subscription?', confirm: 'Renew', description, success: 'The subscription was renewed.' };
    }
    case 'activate':
      return {
        title: 'Mark this subscription active again?',
        confirm: 'Mark active',
        description: 'The grace period is cleared and the subscription carries on as active.',
        success: 'The subscription is active again.',
      };
    case 'expire':
      return {
        title: 'Mark this subscription expired?',
        confirm: 'Mark expired',
        description: `For a subscription that has lapsed, for example after an unpaid grace period. Access ends now: ${readOnly}`,
        success: 'The subscription was marked expired.',
      };
    case 'cancel':
      return action.atPeriodEnd
        ? {
            title: 'Cancel at the end of the billing period?',
            confirm: 'Cancel at period end',
            description: `Access continues until ${date(subscription.current_period_end)}. After that, ${readOnly}`,
            success: 'The subscription will end with its billing period.',
          }
        : {
            title: 'Cancel this subscription now?',
            confirm: 'Cancel now',
            description: `Access ends now: ${readOnly}`,
            success: 'The subscription was cancelled.',
          };
  }
}

export default function SubscriptionDetailPage() {
  const path = usePlatformPath();
  const subscriptionId = positiveInt(useParams().subscriptionId ?? null);
  const subscription = useQuery({
    queryKey: platformKeys.subscription(subscriptionId ?? 0),
    queryFn: () => getSubscription(subscriptionId ?? 0),
    enabled: subscriptionId !== undefined,
  });
  if (subscriptionId === undefined || errorStatus(subscription.error) === 404) {
    return (
      <>
        <PageHeader
          title="Subscription not found"
          eyebrow={<Breadcrumbs items={[{ label: 'Subscriptions', to: path('/subscriptions') }, { label: 'Not found' }]} />}
        />
        <Card>
          <p className="text-sm text-slate-600">There is no subscription with this ID.</p>
        </Card>
      </>
    );
  }
  if (subscription.isPending) return <PageLoader />;
  if (subscription.isError) return <QueryError error={subscription.error} onRetry={() => void subscription.refetch()} />;
  return <SubscriptionDetail subscription={subscription.data} />;
}

function SubscriptionDetail({ subscription }: { subscription: Subscription }) {
  const path = usePlatformPath();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [markingPastDue, setMarkingPastDue] = useState(false);
  const [action, setAction] = useState<StatusAction | null>(null);
  const { status, allows_changes: running } = subscription;

  const mutation = useMutation({
    mutationFn: (next: StatusAction) => {
      if (next.kind === 'renew') return renewSubscription(subscription.id);
      if (next.kind === 'cancel') return cancelSubscription(subscription.id, next.atPeriodEnd);
      return updateSubscription(subscription.id, { status: next.kind === 'activate' ? 'ACTIVE' : 'EXPIRED' });
    },
    onSuccess: (_updated, done) => {
      setAction(null);
      toast.success(describe(done, subscription).success);
      void queryClient.invalidateQueries({ queryKey: platformKeys.all });
    },
  });

  function open(next: StatusAction) {
    mutation.reset();
    setAction(next);
  }

  const dialog = action && describe(action, subscription);
  const actions: { label: string; action?: StatusAction; danger?: boolean; onClick?: () => void }[] = [];
  if (!(status === 'ACTIVE' && subscription.billing_cycle === 'NONE')) actions.push({ label: 'Renew', action: { kind: 'renew' } });
  if (running) {
    if (status === 'ACTIVE') actions.push({ label: 'Mark past due', onClick: () => setMarkingPastDue(true) });
    if (status === 'PAST_DUE') actions.push({ label: 'Mark active', action: { kind: 'activate' } });
    if (status !== 'CANCELLED' && periodRunning(subscription)) {
      actions.push({ label: 'Cancel at period end', action: { kind: 'cancel', atPeriodEnd: true } });
    }
    actions.push({ label: 'Cancel now', action: { kind: 'cancel', atPeriodEnd: false }, danger: true });
    if (status !== 'CANCELLED') actions.push({ label: 'Mark expired', action: { kind: 'expire' }, danger: true });
  }

  return (
    <>
      <PageHeader
        eyebrow={
          <Breadcrumbs
            items={[{ label: 'Subscriptions', to: path('/subscriptions') }, { label: subscription.organization.name }]}
          />
        }
        title={`${subscription.organization.name} subscription`}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <span>{subscription.plan.name} plan</span>
            <SubscriptionStatusBadge status={status} />
          </span>
        }
        actions={
          <Button variant="secondary" onClick={() => setEditing(true)}>
            <Pencil className="size-4" aria-hidden />
            Edit
          </Button>
        }
      />

      {!running && (
        <Alert tone="warning" className="mb-6" title="Access has ended">
          {subscription.organization.name} is read-only: its data stays visible, but tickets, replies, files, categories,
          invitations and automation settings can't be added or changed until the subscription is renewed.
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Details" description="Dates are in UTC." className="lg:col-span-2">
          <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
            <Detail label="Organization">
              <Link
                to={path(`/organizations/${subscription.organization.id}`)}
                className="font-medium text-brand-700 hover:underline"
              >
                {subscription.organization.name}
              </Link>
            </Detail>
            <Detail label="Plan">
              <Link to={path(`/plans/${subscription.plan.id}`)} className="font-medium text-brand-700 hover:underline">
                {subscription.plan.name}
              </Link>
              {!subscription.plan.is_active && <span className="ml-2 text-slate-500">(inactive plan)</span>}
            </Detail>
            <Detail label="Billing cycle">{BILLING_CYCLE_LABELS[subscription.billing_cycle]}</Detail>
            <Detail label="Started">{date(subscription.starts_at)}</Detail>
            <Detail label="Current period">
              {subscription.current_period_start
                ? `${date(subscription.current_period_start)} – ${date(subscription.current_period_end)}`
                : 'None'}
            </Detail>
            {status === 'TRIAL' && <Detail label="Trial ends">{date(subscription.trial_ends_at)}</Detail>}
            {status === 'PAST_DUE' && <Detail label="Grace period ends">{date(subscription.grace_period_ends_at)}</Detail>}
            {subscription.ended_at && (
              <Detail label={running ? 'Access ends' : 'Access ended'}>{date(subscription.ended_at)}</Detail>
            )}
          </dl>
        </Card>

        <Card title="Status" description="Changed by hand: DeskFlow doesn't process payments yet.">
          <div className="flex flex-col items-start gap-2">
            {actions.map((item) => (
              <Button
                key={item.label}
                variant={item.danger ? 'ghostDanger' : 'secondary'}
                size="sm"
                onClick={() => (item.action ? open(item.action) : item.onClick?.())}
              >
                {item.label}
              </Button>
            ))}
          </div>
          <Link
            to={`${path('/audit-logs')}?organization=${subscription.organization.id}`}
            className="mt-4 inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"
          >
            History <ArrowRight className="size-4" aria-hidden />
          </Link>
        </Card>
      </div>

      <EditSubscriptionDialog open={editing} onClose={() => setEditing(false)} subscription={subscription} />
      <PastDueDialog open={markingPastDue} onClose={() => setMarkingPastDue(false)} subscription={subscription} />
      {action && dialog && (
        <ConfirmDialog
          open
          title={dialog.title}
          description={dialog.description}
          confirmLabel={dialog.confirm}
          danger={action.kind === 'expire' || (action.kind === 'cancel' && !action.atPeriodEnd)}
          pending={mutation.isPending}
          error={mutation.isError ? toApiError(mutation.error).message : null}
          onConfirm={() => mutation.mutate(action)}
          onClose={() => setAction(null)}
        />
      )}
    </>
  );
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-slate-500">{label}</dt>
      <dd className="mt-0.5 text-slate-900">{children}</dd>
    </div>
  );
}

const editSchema = z.object({
  plan: z.string().min(1, 'Choose a plan.'),
  billing_cycle: z.enum(['MONTHLY', 'YEARLY', 'NONE']),
  current_period_start: z.string(),
  current_period_end: z.string(),
  trial_ends_at: z.string(),
  grace_period_ends_at: z.string(),
});

type EditValues = z.infer<typeof editSchema>;
const EDIT_FIELDS = ['plan', 'billing_cycle', 'current_period_start', 'current_period_end', 'trial_ends_at', 'grace_period_ends_at'] as const;

function editValues(subscription: Subscription): EditValues {
  const day = (iso: string | null) => (iso ? utcDay(iso) : '');
  return {
    plan: String(subscription.plan.id),
    billing_cycle: subscription.billing_cycle,
    current_period_start: day(subscription.current_period_start),
    current_period_end: day(subscription.current_period_end),
    trial_ends_at: day(subscription.trial_ends_at),
    grace_period_ends_at: day(subscription.grace_period_ends_at),
  };
}

interface SubscriptionDialogProps {
  open: boolean;
  onClose: () => void;
  subscription: Subscription;
}

function EditSubscriptionDialog({ open, onClose, subscription }: SubscriptionDialogProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const plans = useAllPlans();
  const [formError, setFormError] = useState<string | null>(null);
  const initial = editValues(subscription);
  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<EditValues>({ resolver: zodResolver(editSchema), values: initial });

  function close() {
    reset();
    setFormError(null);
    onClose();
  }

  async function submit(values: EditValues) {
    setFormError(null);
    // Only what changed is sent; days become the start or end of that day in UTC.
    const changes: SubscriptionChanges = {};
    if (values.plan !== initial.plan) changes.plan = Number(values.plan);
    if (values.billing_cycle !== initial.billing_cycle) changes.billing_cycle = values.billing_cycle;
    if (values.current_period_start !== initial.current_period_start) {
      changes.current_period_start = values.current_period_start ? startOfUtcDay(values.current_period_start) : null;
    }
    if (values.current_period_end !== initial.current_period_end) {
      changes.current_period_end = values.current_period_end ? endOfUtcDay(values.current_period_end) : null;
    }
    if (values.trial_ends_at !== initial.trial_ends_at) {
      if (!values.trial_ends_at) {
        setError('trial_ends_at', { message: 'A trial needs its last day.' });
        return;
      }
      changes.trial_ends_at = endOfUtcDay(values.trial_ends_at);
    }
    if (values.grace_period_ends_at !== initial.grace_period_ends_at) {
      changes.grace_period_ends_at = values.grace_period_ends_at ? endOfUtcDay(values.grace_period_ends_at) : null;
    }
    if (Object.keys(changes).length === 0) {
      close();
      return;
    }
    try {
      await updateSubscription(subscription.id, changes);
      toast.success('The subscription was saved.');
      void queryClient.invalidateQueries({ queryKey: platformKeys.all });
      close();
    } catch (error) {
      setFormError(applyApiErrors(error, setError, EDIT_FIELDS));
    }
  }

  const choices = plans.data?.filter((plan) => plan.is_active || plan.id === subscription.plan.id) ?? [];

  return (
    <Dialog
      open={open}
      onClose={close}
      title="Edit subscription"
      description="Days are in UTC. Use the status actions to renew, cancel or change the status."
    >
      <form onSubmit={handleSubmit(submit)} noValidate className="space-y-4">
        {formError && <Alert tone="error">{formError}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField
            label="Plan"
            hint="A different plan must be active."
            error={errors.plan?.message}
            {...register('plan')}
          >
            {choices.length === 0 && <option value={String(subscription.plan.id)}>{subscription.plan.name}</option>}
            {choices.map((plan) => (
              <option key={plan.id} value={plan.id}>
                {plan.name}
                {!plan.is_active && ' (inactive)'}
              </option>
            ))}
          </SelectField>
          <SelectField label="Billing cycle" error={errors.billing_cycle?.message} {...register('billing_cycle')}>
            {BILLING_CYCLES.map((cycle) => (
              <option key={cycle} value={cycle}>
                {BILLING_CYCLE_LABELS[cycle]}
              </option>
            ))}
          </SelectField>
          <TextField
            label="Current period starts"
            type="date"
            error={errors.current_period_start?.message}
            {...register('current_period_start')}
          />
          <TextField
            label="Current period ends"
            type="date"
            hint="Through the end of that day."
            error={errors.current_period_end?.message}
            {...register('current_period_end')}
          />
          {subscription.status === 'TRIAL' && (
            <TextField label="Last day of the trial" type="date" error={errors.trial_ends_at?.message} {...register('trial_ends_at')} />
          )}
          {subscription.status === 'PAST_DUE' && (
            <TextField
              label="Last day of the grace period"
              type="date"
              error={errors.grace_period_ends_at?.message}
              {...register('grace_period_ends_at')}
            />
          )}
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={close}>
            Cancel
          </Button>
          <Button type="submit" loading={isSubmitting}>
            Save changes
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

const pastDueSchema = z.object({ grace_period_ends_at: z.string().min(1, 'Choose the last day of the grace period.') });

function PastDueDialog({ open, onClose, subscription }: SubscriptionDialogProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(pastDueSchema), defaultValues: { grace_period_ends_at: '' } });

  function close() {
    reset();
    setFormError(null);
    onClose();
  }

  async function submit(values: z.infer<typeof pastDueSchema>) {
    setFormError(null);
    try {
      await updateSubscription(subscription.id, {
        status: 'PAST_DUE',
        grace_period_ends_at: endOfUtcDay(values.grace_period_ends_at),
      });
      toast.success('The subscription is now past due.');
      void queryClient.invalidateQueries({ queryKey: platformKeys.all });
      close();
    } catch (error) {
      setFormError(applyApiErrors(error, setError, ['grace_period_ends_at']));
    }
  }

  return (
    <Dialog
      open={open}
      onClose={close}
      size="sm"
      title="Mark past due?"
      description={`${subscription.organization.name} keeps full access until the grace period ends. After that it becomes read-only unless the subscription is marked active or renewed.`}
    >
      <form onSubmit={handleSubmit(submit)} noValidate className="space-y-4">
        {formError && <Alert tone="error">{formError}</Alert>}
        <TextField
          label="Last day of the grace period (UTC)"
          type="date"
          error={errors.grace_period_ends_at?.message}
          {...register('grace_period_ends_at')}
        />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={close}>
            Cancel
          </Button>
          <Button type="submit" loading={isSubmitting}>
            Mark past due
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
