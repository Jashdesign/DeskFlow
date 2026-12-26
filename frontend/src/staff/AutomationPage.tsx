import { zodResolver } from '@hookform/resolvers/zod';
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Pencil, Plus, Trash2, Workflow } from 'lucide-react';
import { useState } from 'react';
import { Controller, useForm, useWatch } from 'react-hook-form';
import { z } from 'zod';

import {
  createAssignmentRule,
  deleteAssignmentRule,
  getAutomationSettings,
  listAssignmentRules,
  updateAssignmentRule,
  updateAutomationSettings,
} from '@/api/automation';
import { toApiError } from '@/api/errors';
import type { AssignmentRule, AutomationSettings, Category, Employee } from '@/api/types';
import { PageHeader } from '@/components/layout/PageHeader';
import { Alert } from '@/components/ui/Alert';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { ConfirmDialog, Dialog } from '@/components/ui/Dialog';
import { EmptyState, PageLoader, QueryError, Spinner } from '@/components/ui/Feedback';
import { SelectField, TextField } from '@/components/ui/Field';
import { Pagination } from '@/components/ui/Pagination';
import { Switch } from '@/components/ui/Switch';
import { useToast } from '@/components/ui/toast';
import { applyApiErrors } from '@/lib/forms';
import { formatDateTime, formatMinutes, fullName } from '@/lib/format';

import { useStaff } from './context';
import { staffKeys, useAllCategories, useAssignees } from './queries';

// The ranges the API accepts (apps/automation/models.py).
const LIMITS = {
  first_response_sla_minutes: [15, 30 * 1440],
  resolution_sla_minutes: [15, 90 * 1440],
  customer_waiting_reminder_minutes: [60, 30 * 1440],
} as const;
const AUTO_CLOSE_DAYS = [1, 90] as const;

// 2880 -> "2880 minutes (2 days)".
const inMinutes = (minutes: number) => (minutes < 60 ? `${minutes} minutes` : `${minutes} minutes (${formatMinutes(minutes)})`);

function minutesField([low, high]: readonly [number, number]) {
  return z
    .number({ error: 'Enter a number of minutes.' })
    .int('Use whole minutes.')
    .min(low, `Use at least ${inMinutes(low)}.`)
    .max(high, `Use at most ${inMinutes(high)}.`);
}

const settingsSchema = z
  .object({
    is_enabled: z.boolean(),
    category_auto_assignment_enabled: z.boolean(),
    sla_enabled: z.boolean(),
    first_response_sla_minutes: minutesField(LIMITS.first_response_sla_minutes),
    resolution_sla_minutes: minutesField(LIMITS.resolution_sla_minutes),
    sla_escalation_enabled: z.boolean(),
    customer_reminders_enabled: z.boolean(),
    customer_waiting_reminder_minutes: minutesField(LIMITS.customer_waiting_reminder_minutes),
    auto_close_enabled: z.boolean(),
    auto_close_resolved_after_days: z
      .number({ error: 'Enter a number of days.' })
      .int('Use whole days.')
      .min(AUTO_CLOSE_DAYS[0], `Use at least ${AUTO_CLOSE_DAYS[0]} day.`)
      .max(AUTO_CLOSE_DAYS[1], `Use at most ${AUTO_CLOSE_DAYS[1]} days.`),
  })
  .refine((values) => values.resolution_sla_minutes >= values.first_response_sla_minutes, {
    path: ['resolution_sla_minutes'],
    message: "Can't be shorter than the first-response target.",
  });

type SettingsValues = z.infer<typeof settingsSchema>;
const SETTINGS_FIELDS = Object.keys(settingsSchema.shape) as (keyof SettingsValues)[];

const settingsKey = (slug: string) => [...staffKeys.automation(slug), 'settings'] as const;
const rulesKey = (slug: string) => [...staffKeys.automation(slug), 'rules'] as const;

export default function AutomationPage() {
  const { slug } = useStaff();
  const settings = useQuery({ queryKey: settingsKey(slug), queryFn: () => getAutomationSettings(slug) });

  return (
    <>
      <PageHeader
        title="Automation"
        description="Assign new tickets, track response targets, remind customers and close resolved tickets automatically."
      />
      <Alert tone="info" title="How timings work" className="mb-6 max-w-4xl">
        <ul className="list-disc space-y-1 pl-5">
          <li>All timings run on calendar time, around the clock. Business hours, weekends and holidays are not taken into account.</li>
          <li>SLA deadlines are fixed when a ticket is created, so changes here apply to new tickets only.</li>
          <li>The first-response target is met by the first public reply from your team; internal notes don't count.</li>
        </ul>
      </Alert>
      <div className="max-w-4xl space-y-6">
        {settings.isPending ? (
          <PageLoader />
        ) : settings.isError ? (
          <QueryError error={settings.error} onRetry={() => void settings.refetch()} />
        ) : (
          <SettingsForm settings={settings.data} />
        )}
        <AssignmentRules />
      </div>
    </>
  );
}

function toValues(settings: AutomationSettings): SettingsValues {
  return Object.fromEntries(SETTINGS_FIELDS.map((field) => [field, settings[field]])) as SettingsValues;
}

function SettingsForm({ settings }: { settings: AutomationSettings }) {
  const { slug } = useStaff();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    control,
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isDirty, isSubmitting },
  } = useForm({ resolver: zodResolver(settingsSchema), defaultValues: toValues(settings) });
  const current = useWatch({ control });
  const enabled = Boolean(current.is_enabled);
  const slaEnabled = Boolean(current.sla_enabled);
  const remindersEnabled = Boolean(current.customer_reminders_enabled);
  const autoCloseEnabled = Boolean(current.auto_close_enabled);

  async function submit(values: SettingsValues) {
    setFormError(null);
    try {
      const saved = await updateAutomationSettings(slug, values);
      queryClient.setQueryData(settingsKey(slug), saved);
      reset(toValues(saved));
      toast.success('Automation settings saved.');
    } catch (error) {
      setFormError(applyApiErrors(error, setError, SETTINGS_FIELDS));
    }
  }

  function toggle(name: keyof SettingsValues & `${string}enabled`, label: string, description: string, disabled = false) {
    return (
      <Controller
        control={control}
        name={name}
        render={({ field }) => (
          <Switch
            label={label}
            description={description}
            checked={field.value}
            disabled={disabled}
            onChange={field.onChange}
          />
        )}
      />
    );
  }

  function minutesHint(name: keyof typeof LIMITS) {
    const value = current[name];
    const [low, high] = LIMITS[name];
    const range = `Between ${formatMinutes(low)} and ${formatMinutes(high)}.`;
    return value && Number.isInteger(value) && value > 0 ? `${formatMinutes(value)}. ${range}` : range;
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate className="space-y-6">
      {formError && <Alert tone="error">{formError}</Alert>}
      <Card title="Automation" description={`Last changed ${formatDateTime(settings.updated_at)}.`}>
        {toggle('is_enabled', 'Run automation', 'Master switch: when off, none of the automations below run.')}
      </Card>

      <Card title="Assignment">
        {toggle(
          'category_auto_assignment_enabled',
          'Assign new tickets by category',
          'New tickets in a category with an active assignment rule go to the rule’s employee. Existing tickets are not reassigned.',
          !enabled,
        )}
      </Card>

      <Card title="Response targets (SLA)">
        <div className="space-y-5">
          {toggle('sla_enabled', 'Track SLA targets', 'Set a first-response and a resolution deadline on each new ticket.', !enabled)}
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField
              label="First response within (minutes)"
              type="number"
              inputMode="numeric"
              min={LIMITS.first_response_sla_minutes[0]}
              max={LIMITS.first_response_sla_minutes[1]}
              disabled={!enabled || !slaEnabled}
              hint={minutesHint('first_response_sla_minutes')}
              error={errors.first_response_sla_minutes?.message}
              {...register('first_response_sla_minutes', { valueAsNumber: true })}
            />
            <TextField
              label="Resolution within (minutes)"
              type="number"
              inputMode="numeric"
              min={LIMITS.resolution_sla_minutes[0]}
              max={LIMITS.resolution_sla_minutes[1]}
              disabled={!enabled || !slaEnabled}
              hint={minutesHint('resolution_sla_minutes')}
              error={errors.resolution_sla_minutes?.message}
              {...register('resolution_sla_minutes', { valueAsNumber: true })}
            />
          </div>
          {toggle(
            'sla_escalation_enabled',
            'Escalate missed targets',
            'When a deadline passes, notify the assignee and every Company Admin.',
            !enabled || !slaEnabled,
          )}
        </div>
      </Card>

      <Card title="Customer reminders">
        <div className="space-y-5">
          {toggle(
            'customer_reminders_enabled',
            'Remind customers who haven’t replied',
            'Send the customer a reminder when a ticket has been waiting on them for this long.',
            !enabled,
          )}
          <TextField
            className="sm:max-w-xs"
            label="Remind after (minutes)"
            type="number"
            inputMode="numeric"
            min={LIMITS.customer_waiting_reminder_minutes[0]}
            max={LIMITS.customer_waiting_reminder_minutes[1]}
            disabled={!enabled || !remindersEnabled}
            hint={minutesHint('customer_waiting_reminder_minutes')}
            error={errors.customer_waiting_reminder_minutes?.message}
            {...register('customer_waiting_reminder_minutes', { valueAsNumber: true })}
          />
        </div>
      </Card>

      <Card title="Auto-close">
        <div className="space-y-5">
          {toggle(
            'auto_close_enabled',
            'Close resolved tickets automatically',
            'Off by default. When on, resolved tickets are closed after the number of days below; customers can’t reply to closed tickets.',
            !enabled,
          )}
          <TextField
            className="sm:max-w-xs"
            label="Close resolved tickets after (days)"
            type="number"
            inputMode="numeric"
            min={AUTO_CLOSE_DAYS[0]}
            max={AUTO_CLOSE_DAYS[1]}
            disabled={!enabled || !autoCloseEnabled}
            hint={`Between ${AUTO_CLOSE_DAYS[0]} and ${AUTO_CLOSE_DAYS[1]} days.`}
            error={errors.auto_close_resolved_after_days?.message}
            {...register('auto_close_resolved_after_days', { valueAsNumber: true })}
          />
        </div>
      </Card>

      <div className="flex justify-end gap-2">
        <Button variant="secondary" disabled={!isDirty || isSubmitting} onClick={() => reset()}>
          Discard changes
        </Button>
        <Button type="submit" loading={isSubmitting} disabled={!isDirty}>
          Save settings
        </Button>
      </div>
    </form>
  );
}

function AssignmentRules() {
  const { slug } = useStaff();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<AssignmentRule | 'new' | null>(null);
  const [deleting, setDeleting] = useState<AssignmentRule | null>(null);
  const rules = useQuery({
    queryKey: [...rulesKey(slug), page],
    queryFn: () => listAssignmentRules(slug, page),
    placeholderData: keepPreviousData,
  });
  const invalidate = () => queryClient.invalidateQueries({ queryKey: rulesKey(slug) });

  const toggle = useMutation({
    mutationFn: (rule: AssignmentRule) => updateAssignmentRule(slug, rule.id, { is_active: !rule.is_active }),
    onSuccess: (rule) => {
      toast.success(`The rule for ${rule.category.name} is now ${rule.is_active ? 'active' : 'paused'}.`);
      void invalidate();
    },
    onError: (error) => toast.error(toApiError(error).message),
  });
  const remove = useMutation({
    mutationFn: (rule: AssignmentRule) => deleteAssignmentRule(slug, rule.id),
    onSuccess: () => {
      setDeleting(null);
      toast.success('Assignment rule deleted.');
      void invalidate();
    },
  });

  return (
    <Card
      title="Assignment rules"
      description="Each category can have one active rule. Rules only apply while automation and assignment by category are on."
      actions={
        <Button size="sm" onClick={() => setEditing('new')}>
          <Plus className="size-4" aria-hidden />
          New rule
        </Button>
      }
      bodyClassName="p-0"
    >
      {rules.isPending ? (
        <PageLoader />
      ) : rules.isError ? (
        <div className="p-5">
          <QueryError error={rules.error} onRetry={() => void rules.refetch()} />
        </div>
      ) : rules.data.results.length === 0 ? (
        <EmptyState
          icon={Workflow}
          title="No assignment rules yet"
          description="Add a rule to send new tickets in a category straight to the right person."
        />
      ) : (
        <>
          <ul className="divide-y divide-slate-100">
            {rules.data.results.map((rule) => (
              <li key={rule.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3">
                <div className="min-w-0 flex-1 text-sm">
                  <p className="font-medium text-slate-900">{rule.category.name}</p>
                  <p className="truncate text-slate-500">
                    Assigned to {fullName(rule.assignee)} · {rule.assignee.email}
                  </p>
                </div>
                <div className="w-36">
                  <Switch
                    label={rule.is_active ? 'Active' : 'Paused'}
                    checked={rule.is_active}
                    disabled={toggle.isPending && toggle.variables.id === rule.id}
                    onChange={() => toggle.mutate(rule)}
                  />
                </div>
                <div className="flex gap-1">
                  <Button variant="ghost" size="sm" aria-label={`Edit the rule for ${rule.category.name}`} onClick={() => setEditing(rule)}>
                    <Pencil className="size-4" aria-hidden />
                  </Button>
                  <Button
                    variant="ghostDanger"
                    size="sm"
                    aria-label={`Delete the rule for ${rule.category.name}`}
                    onClick={() => {
                      remove.reset();
                      setDeleting(rule);
                    }}
                  >
                    <Trash2 className="size-4" aria-hidden />
                  </Button>
                </div>
              </li>
            ))}
          </ul>
          <div className="border-t border-slate-100 px-5 py-3">
            <Pagination page={page} count={rules.data.count} noun={['rule', 'rules']} onPageChange={setPage} />
          </div>
        </>
      )}

      {editing && (
        <RuleDialog
          rule={editing === 'new' ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            void invalidate();
          }}
        />
      )}
      {deleting && (
        <ConfirmDialog
          open
          title="Delete this assignment rule?"
          description={`New tickets in ${deleting.category.name} will no longer be assigned automatically. Tickets already assigned keep their assignee.`}
          confirmLabel="Delete rule"
          danger
          pending={remove.isPending}
          error={remove.isError ? toApiError(remove.error).message : null}
          onConfirm={() => remove.mutate(deleting)}
          onClose={() => setDeleting(null)}
        />
      )}
    </Card>
  );
}

const ruleSchema = z.object({
  category: z.string().min(1, 'Choose a category.'),
  assignee: z.string().min(1, 'Choose an employee.'),
  is_active: z.boolean(),
});

interface RuleDialogProps {
  rule: AssignmentRule | null;
  onClose: () => void;
  onSaved: () => void;
}

function RuleDialog({ rule, onClose, onSaved }: RuleDialogProps) {
  const { slug } = useStaff();
  const categories = useAllCategories(slug);
  const assignees = useAssignees(slug);

  // The form opens once both lists are here: a dropdown can only show the
  // rule's current category and employee when their options exist.
  return (
    <Dialog open onClose={onClose} title={rule ? 'Edit assignment rule' : 'New assignment rule'}>
      {categories.isError || assignees.isError ? (
        <Alert tone="error">The categories or employees couldn't be loaded. Close this dialog and try again.</Alert>
      ) : categories.data && assignees.data ? (
        <RuleForm rule={rule} categories={categories.data} assignees={assignees.data} onClose={onClose} onSaved={onSaved} />
      ) : (
        <Spinner className="py-4" />
      )}
    </Dialog>
  );
}

function RuleForm({
  rule,
  categories,
  assignees,
  onClose,
  onSaved,
}: RuleDialogProps & { categories: Category[]; assignees: Employee[] }) {
  const { slug } = useStaff();
  const toast = useToast();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    control,
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(ruleSchema),
    defaultValues: {
      category: rule ? String(rule.category.id) : '',
      assignee: rule ? String(rule.assignee.id) : '',
      is_active: rule?.is_active ?? true,
    },
  });

  // Only active categories and employees can be chosen; a rule's current
  // values stay listed so editing one field doesn't silently change another.
  const categoryOptions = categories.filter((category) => category.is_active || category.id === rule?.category.id);
  const keepAssignee = rule && !assignees.some((member) => member.id === rule.assignee.id);

  async function submit(values: z.infer<typeof ruleSchema>) {
    setFormError(null);
    const category = Number(values.category);
    const assignee = Number(values.assignee);
    try {
      if (rule) {
        // Send only what changed: an unchanged but now inactive category or
        // employee would otherwise be rejected.
        await updateAssignmentRule(slug, rule.id, {
          ...(category !== rule.category.id && { category }),
          ...(assignee !== rule.assignee.id && { assignee }),
          ...(values.is_active !== rule.is_active && { is_active: values.is_active }),
        });
      } else {
        await createAssignmentRule(slug, { category, assignee, is_active: values.is_active });
      }
      toast.success(rule ? 'Assignment rule updated.' : 'Assignment rule added.');
      onSaved();
    } catch (error) {
      setFormError(applyApiErrors(error, setError, ['category', 'assignee', 'is_active']));
    }
  }

  return (
    <form onSubmit={handleSubmit(submit)} noValidate className="space-y-4">
      {formError && <Alert tone="error">{formError}</Alert>}
      <SelectField label="Category" error={errors.category?.message} {...register('category')}>
        <option value="">Choose a category</option>
        {categoryOptions.map((category) => (
          <option key={category.id} value={category.id}>
            {category.name}
            {category.is_active ? '' : ' (inactive)'}
          </option>
        ))}
      </SelectField>
      <SelectField label="Assign new tickets to" error={errors.assignee?.message} {...register('assignee')}>
        <option value="">Choose an employee</option>
        {keepAssignee && rule && (
          <option value={rule.assignee.id}>{fullName(rule.assignee)} (no longer active)</option>
        )}
        {assignees.map((member) => (
          <option key={member.id} value={member.id}>
            {fullName(member)} · {member.email}
          </option>
        ))}
      </SelectField>
      <Controller
        control={control}
        name="is_active"
        render={({ field }) => (
          <Switch
            label="Active"
            description="Paused rules are kept but don't assign tickets."
            checked={field.value}
            onChange={field.onChange}
          />
        )}
      />
      <div className="flex justify-end gap-2 pt-2">
        <Button variant="secondary" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" loading={isSubmitting}>
          {rule ? 'Save rule' : 'Add rule'}
        </Button>
      </div>
    </form>
  );
}
