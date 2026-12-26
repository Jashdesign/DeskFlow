import { zodResolver } from '@hookform/resolvers/zod';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useForm, useWatch } from 'react-hook-form';
import { z } from 'zod';

import { assignSubscription, listOrganizations } from '@/api/platform';
import { fetchAllPages } from '@/api/request';
import type { PlatformOrganizationSummary, Subscription } from '@/api/types';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { SelectField, TextField } from '@/components/ui/Field';
import { useToast } from '@/components/ui/toast';
import { applyApiErrors } from '@/lib/forms';
import { BILLING_CYCLES, BILLING_CYCLE_LABELS } from '@/lib/labels';

import { endOfUtcDay, platformKeys, useAllPlans } from './context';

const assignSchema = z
  .object({
    organization: z.string().min(1, 'Choose an organization.'),
    plan: z.string().min(1, 'Choose a plan.'),
    status: z.enum(['TRIAL', 'ACTIVE']),
    billing_cycle: z.enum(['MONTHLY', 'YEARLY', 'NONE']),
    trial_ends_at: z.string(),
  })
  .refine((values) => values.status !== 'TRIAL' || values.trial_ends_at, {
    path: ['trial_ends_at'],
    message: 'Choose the last day of the trial.',
  });

type AssignValues = z.infer<typeof assignSchema>;

interface AssignSubscriptionDialogProps {
  open: boolean;
  onClose: () => void;
  /** Fixed when assigning from an organization's page; otherwise chosen from those without one. */
  organization?: PlatformOrganizationSummary;
  onAssigned?: (subscription: Subscription) => void;
}

export function AssignSubscriptionDialog({ open, onClose, organization, onAssigned }: AssignSubscriptionDialogProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const plans = useAllPlans();
  const unsubscribed = useQuery({
    queryKey: [...platformKeys.organizations, 'without-subscription'],
    queryFn: () => fetchAllPages((page) => listOrganizations({ subscription_status: 'NONE', ordering: 'name', page })),
    enabled: open && !organization,
  });
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    setError,
    control,
    formState: { errors, isSubmitting },
  } = useForm<AssignValues>({
    resolver: zodResolver(assignSchema),
    defaultValues: {
      organization: organization ? String(organization.id) : '',
      plan: '',
      status: 'ACTIVE',
      billing_cycle: 'MONTHLY',
      trial_ends_at: '',
    },
  });
  const isTrial = useWatch({ control, name: 'status' }) === 'TRIAL';

  function close() {
    reset();
    setFormError(null);
    onClose();
  }

  async function submit(values: AssignValues) {
    setFormError(null);
    try {
      const subscription = await assignSubscription({
        organization: Number(values.organization),
        plan: Number(values.plan),
        status: values.status,
        billing_cycle: values.billing_cycle,
        trial_ends_at: values.status === 'TRIAL' ? endOfUtcDay(values.trial_ends_at) : undefined,
      });
      toast.success(`${subscription.organization.name} is now on the ${subscription.plan.name} plan.`);
      void queryClient.invalidateQueries({ queryKey: platformKeys.all });
      reset();
      onClose();
      onAssigned?.(subscription);
    } catch (error) {
      setFormError(applyApiErrors(error, setError, ['organization', 'plan', 'status', 'billing_cycle', 'trial_ends_at']));
    }
  }

  const activePlans = plans.data?.filter((plan) => plan.is_active) ?? [];

  return (
    <Dialog
      open={open}
      onClose={close}
      title={organization ? `Assign a plan to ${organization.name}` : 'Assign a subscription'}
      description="Subscriptions are managed by hand: DeskFlow doesn't process payments yet. This records which plan the organization is on and what it may use."
    >
      <form onSubmit={handleSubmit(submit)} noValidate className="space-y-4">
        {formError && <Alert tone="error">{formError}</Alert>}
        {!organization && (
          <SelectField
            label="Organization"
            error={errors.organization?.message}
            hint={unsubscribed.isError ? "The organizations couldn't be loaded." : 'Organizations that have no subscription yet.'}
            {...register('organization')}
          >
            <option value="">{unsubscribed.isPending ? 'Loading…' : 'Choose an organization'}</option>
            {unsubscribed.data?.map((candidate) => (
              <option key={candidate.id} value={candidate.id}>
                {candidate.name} ({candidate.slug})
              </option>
            ))}
          </SelectField>
        )}
        <SelectField
          label="Plan"
          error={errors.plan?.message}
          hint={plans.isError ? "The plans couldn't be loaded." : 'Only active plans can be assigned.'}
          {...register('plan')}
        >
          <option value="">{plans.isPending ? 'Loading…' : 'Choose a plan'}</option>
          {activePlans.map((plan) => (
            <option key={plan.id} value={plan.id}>
              {plan.name}
            </option>
          ))}
        </SelectField>
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField label="Status" error={errors.status?.message} {...register('status')}>
            <option value="ACTIVE">Active</option>
            <option value="TRIAL">Trial</option>
          </SelectField>
          <SelectField
            label="Billing cycle"
            error={errors.billing_cycle?.message}
            hint="Active monthly and yearly subscriptions start their first period now."
            {...register('billing_cycle')}
          >
            {BILLING_CYCLES.map((cycle) => (
              <option key={cycle} value={cycle}>
                {BILLING_CYCLE_LABELS[cycle]}
              </option>
            ))}
          </SelectField>
        </div>
        {isTrial && (
          <TextField
            label="Last day of the trial (UTC)"
            type="date"
            error={errors.trial_ends_at?.message}
            {...register('trial_ends_at')}
          />
        )}
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={close}>
            Cancel
          </Button>
          <Button type="submit" loading={isSubmitting}>
            Assign plan
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
