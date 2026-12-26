import { zodResolver } from '@hookform/resolvers/zod';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Controller, useForm } from 'react-hook-form';
import { z } from 'zod';

import { toApiError } from '@/api/errors';
import { createPlan, updatePlan } from '@/api/platform';
import type { Plan, PlanInput } from '@/api/types';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { TextAreaField, TextField } from '@/components/ui/Field';
import { Switch } from '@/components/ui/Switch';
import { useToast } from '@/components/ui/toast';
import { applyApiErrors } from '@/lib/forms';

import { platformKeys } from './context';

const MB = 1024 * 1024;
const PRICE = /^(\d{1,8}(\.\d{1,2})?)?$/;
const WHOLE_NUMBER = /^\d*$/;

const planSchema = z
  .object({
    name: z.string().trim().min(1, 'Enter a name.').max(100, 'Use at most 100 characters.'),
    code: z
      .string()
      .trim()
      .toLowerCase()
      .min(1, 'Enter a code.')
      .max(50, 'Use at most 50 characters.')
      .regex(/^[-a-z0-9_]+$/, 'Use lowercase letters, numbers, hyphens or underscores, e.g. starter.'),
    description: z.string().trim(),
    monthly_price: z.string().trim().regex(PRICE, 'Enter an amount such as 19 or 19.50.'),
    annual_price: z.string().trim().regex(PRICE, 'Enter an amount such as 190 or 190.50.'),
    currency: z
      .string()
      .trim()
      .toUpperCase()
      .regex(/^([A-Z]{3})?$/, 'Use a three-letter currency code such as USD.'),
    max_staff_members: z
      .string()
      .trim()
      .regex(WHOLE_NUMBER, 'Enter a whole number.')
      .refine((value) => value !== '0', 'Allow at least 1, or leave it empty for no limit.'),
    max_monthly_tickets: z.string().trim().regex(WHOLE_NUMBER, 'Enter a whole number.'),
    max_storage_mb: z
      .string()
      .trim()
      .regex(/^(\d+(\.\d+)?)?$/, 'Enter a number of megabytes.'),
    attachments_enabled: z.boolean(),
    automation_enabled: z.boolean(),
    sla_enabled: z.boolean(),
    is_active: z.boolean(),
    is_default: z.boolean(),
  })
  .refine((values) => !(values.monthly_price || values.annual_price) || values.currency, {
    path: ['currency'],
    message: 'Enter the currency of the prices.',
  });

type PlanValues = z.infer<typeof planSchema>;

const NEW_PLAN: PlanValues = {
  name: '',
  code: '',
  description: '',
  monthly_price: '',
  annual_price: '',
  currency: '',
  max_staff_members: '',
  max_monthly_tickets: '',
  max_storage_mb: '',
  attachments_enabled: true,
  automation_enabled: true,
  sla_enabled: true,
  is_active: true,
  is_default: false,
};

const optional = (value: number | null) => (value === null ? '' : String(value));

function toValues(plan: Plan): PlanValues {
  return {
    name: plan.name,
    code: plan.code,
    description: plan.description,
    monthly_price: plan.monthly_price ?? '',
    annual_price: plan.annual_price ?? '',
    currency: plan.currency,
    max_staff_members: optional(plan.max_staff_members),
    max_monthly_tickets: optional(plan.max_monthly_tickets),
    max_storage_mb: optional(plan.max_storage_bytes === null ? null : plan.max_storage_bytes / MB),
    attachments_enabled: plan.attachments_enabled,
    automation_enabled: plan.automation_enabled,
    sla_enabled: plan.sla_enabled,
    is_active: plan.is_active,
    is_default: plan.is_default,
  };
}

/** Empty limits mean unlimited; storage is entered in megabytes. */
function toInput({ max_storage_mb, ...values }: PlanValues): PlanInput {
  const limit = (value: string) => (value === '' ? null : Number(value));
  return {
    ...values,
    monthly_price: values.monthly_price || null,
    annual_price: values.annual_price || null,
    max_staff_members: limit(values.max_staff_members),
    max_monthly_tickets: limit(values.max_monthly_tickets),
    max_storage_bytes: max_storage_mb === '' ? null : Math.round(Number(max_storage_mb) * MB),
  };
}

const FIELDS = [
  'name',
  'code',
  'description',
  'monthly_price',
  'annual_price',
  'currency',
  'max_staff_members',
  'max_monthly_tickets',
  'attachments_enabled',
  'automation_enabled',
  'sla_enabled',
  'is_active',
  'is_default',
] as const;

interface PlanFormDialogProps {
  open: boolean;
  onClose: () => void;
  /** The plan to edit; without one a new plan is created. */
  plan?: Plan;
  onSaved?: (plan: Plan) => void;
}

export function PlanFormDialog({ open, onClose, plan, onSaved }: PlanFormDialogProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    control,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<PlanValues>({ resolver: zodResolver(planSchema), values: plan ? toValues(plan) : NEW_PLAN });

  function close() {
    reset();
    setFormError(null);
    onClose();
  }

  async function submit(values: PlanValues) {
    setFormError(null);
    try {
      let saved: Plan;
      if (plan) {
        // Only what changed is sent, so untouched values are never rewritten.
        const before = toInput(toValues(plan));
        const changes = Object.fromEntries(
          Object.entries(toInput(values)).filter(([key, value]) => key !== 'code' && before[key as keyof PlanInput] !== value),
        ) as Partial<PlanInput>;
        saved = Object.keys(changes).length ? await updatePlan(plan.id, changes) : plan;
      } else {
        saved = await createPlan(toInput(values));
      }
      toast.success(plan ? `${saved.name} was saved.` : `The ${saved.name} plan was created.`);
      void queryClient.invalidateQueries({ queryKey: platformKeys.all });
      close();
      onSaved?.(saved);
    } catch (error) {
      setFormError(applyApiErrors(error, setError, FIELDS, ['max_storage_bytes']));
      const storageErrors = toApiError(error).fieldErrors.max_storage_bytes;
      if (storageErrors) setError('max_storage_mb', { type: 'server', message: storageErrors.join(' ') });
    }
  }

  const switchField = (name: 'attachments_enabled' | 'automation_enabled' | 'sla_enabled', label: string, description: string) => (
    <Controller
      control={control}
      name={name}
      render={({ field }) => <Switch checked={field.value} onChange={field.onChange} label={label} description={description} />}
    />
  );

  return (
    <Dialog
      open={open}
      onClose={close}
      size="lg"
      title={plan ? `Edit ${plan.name}` : 'New plan'}
      description="Prices are for reference only: DeskFlow takes no payments. Leave a limit empty for no limit."
    >
      <form onSubmit={handleSubmit(submit)} noValidate className="space-y-5">
        {formError && <Alert tone="error">{formError}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Name" error={errors.name?.message} {...register('name')} />
          {plan ? (
            <div>
              <p className="mb-1.5 text-sm font-medium text-slate-700">Code</p>
              <p className="flex h-10 items-center text-sm text-slate-600">{plan.code}</p>
            </div>
          ) : (
            <TextField
              label="Code"
              autoCapitalize="none"
              spellCheck={false}
              hint="A stable identifier, e.g. starter. It can't be changed later."
              error={errors.code?.message}
              {...register('code')}
            />
          )}
        </div>
        <TextAreaField label="Description" rows={3} error={errors.description?.message} {...register('description')} />

        <fieldset className="grid gap-4 sm:grid-cols-3">
          <legend className="mb-2 text-sm font-semibold text-slate-900">Prices</legend>
          <TextField label="Monthly price" inputMode="decimal" error={errors.monthly_price?.message} {...register('monthly_price')} />
          <TextField label="Yearly price" inputMode="decimal" error={errors.annual_price?.message} {...register('annual_price')} />
          <TextField
            label="Currency"
            autoCapitalize="characters"
            maxLength={3}
            hint="Required with a price."
            error={errors.currency?.message}
            {...register('currency')}
          />
        </fieldset>

        <fieldset className="grid gap-4 sm:grid-cols-3">
          <legend className="mb-2 text-sm font-semibold text-slate-900">Limits</legend>
          <TextField
            label="Active staff members"
            inputMode="numeric"
            hint="Company Admins and Support Agents."
            error={errors.max_staff_members?.message}
            {...register('max_staff_members')}
          />
          <TextField
            label="Tickets per month"
            inputMode="numeric"
            hint="0 allows none."
            error={errors.max_monthly_tickets?.message}
            {...register('max_monthly_tickets')}
          />
          <TextField
            label="File storage (MB)"
            inputMode="decimal"
            hint="1024 MB = 1 GB. 0 allows none."
            error={errors.max_storage_mb?.message}
            {...register('max_storage_mb')}
          />
        </fieldset>

        <fieldset className="space-y-4">
          <legend className="mb-2 text-sm font-semibold text-slate-900">Features</legend>
          {switchField('attachments_enabled', 'File attachments', 'Files on tickets and replies.')}
          {switchField('automation_enabled', 'Automation', 'Assignment rules, customer reminders and auto-close.')}
          {switchField('sla_enabled', 'SLA', 'Response and resolution targets with breach escalation.')}
        </fieldset>

        {!plan && (
          <fieldset className="space-y-4">
            <legend className="mb-2 text-sm font-semibold text-slate-900">Availability</legend>
            <Controller
              control={control}
              name="is_active"
              render={({ field }) => (
                <Switch
                  checked={field.value}
                  onChange={field.onChange}
                  label="Active"
                  description="Only active plans can be assigned. Make a plan the default from its page."
                />
              )}
            />
          </fieldset>
        )}

        <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
          <Button variant="secondary" onClick={close}>
            Cancel
          </Button>
          <Button type="submit" loading={isSubmitting}>
            {plan ? 'Save changes' : 'Create plan'}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
