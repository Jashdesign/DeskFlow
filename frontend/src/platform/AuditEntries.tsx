import { Fragment } from 'react';
import { Link } from 'react-router';

import type { AuditLogEntry, AuditValue, BillingCycle, SubscriptionStatus } from '@/api/types';
import { formatDateTime, formatFileSize, formatLimit, formatUtcDateTime, fullName } from '@/lib/format';
import { AUDIT_ACTION_LABELS, AUDIT_FIELD_LABELS, BILLING_CYCLE_LABELS, SUBSCRIPTION_STATUS_LABELS } from '@/lib/labels';

import { usePlatformPath } from './context';

const ISO_DATETIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/;

const LIMIT_FIELDS = new Set(['max_staff_members', 'max_monthly_tickets', 'max_storage_bytes']);
const PRICE_FIELDS = new Set(['monthly_price', 'annual_price']);

function formatValue(field: string, value: AuditValue, currency: string) {
  if (LIMIT_FIELDS.has(field) && (value === null || typeof value === 'number')) {
    return formatLimit(value, field === 'max_storage_bytes' ? formatFileSize : String);
  }
  if (typeof value === 'string' && value) {
    if (PRICE_FIELDS.has(field)) return `${value} ${currency}`.trim();
    if (field === 'status') return SUBSCRIPTION_STATUS_LABELS[value as SubscriptionStatus] ?? value;
    if (field === 'billing_cycle') return BILLING_CYCLE_LABELS[value as BillingCycle] ?? value;
  }
  if (value === null || value === '') return '—';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (typeof value === 'string' && ISO_DATETIME.test(value)) return formatUtcDateTime(value);
  return String(value);
}

function fieldLabel(field: string) {
  const words = field.replace(/_/g, ' ');
  return AUDIT_FIELD_LABELS[field] ?? words.charAt(0).toUpperCase() + words.slice(1);
}

function Target({ entry }: { entry: AuditLogEntry }) {
  const path = usePlatformPath();
  const linkClass = 'font-medium text-brand-700 hover:underline';
  if (entry.target_type === 'PLAN') {
    // Plans deleted before their name was recorded fall back to what the entry holds.
    const recorded = entry.new_values.name ?? entry.previous_values.name;
    const label = entry.target_name ?? (typeof recorded === 'string' ? recorded : `Plan #${entry.target_id}`);
    if (entry.action === 'PLAN_DELETED') return <span>{label}</span>;
    return (
      <Link to={path(`/plans/${entry.target_id}`)} className={linkClass}>
        {label}
      </Link>
    );
  }
  if (!entry.organization) return null;
  return (
    <Link to={path(`/organizations/${entry.organization.id}`)} className={linkClass}>
      {entry.organization.name}
    </Link>
  );
}

function Changes({ entry }: { entry: AuditLogEntry }) {
  const { previous_values: previous, new_values: next } = entry;
  const fields = [...new Set([...Object.keys(previous), ...Object.keys(next)])];
  if (fields.length === 0) return null;
  const recordedCurrency = next.currency ?? previous.currency;
  const currency = typeof recordedCurrency === 'string' ? recordedCurrency : '';
  const show = (field: string, value: AuditValue) => formatValue(field, value, currency);
  return (
    <details className="mt-1 text-sm">
      <summary className="w-fit cursor-pointer text-xs font-medium text-slate-500 hover:text-slate-800">Details</summary>
      <dl className="mt-2 grid gap-x-4 gap-y-1 rounded-lg bg-slate-50 px-3 py-2 sm:grid-cols-[minmax(0,12rem)_1fr]">
        {fields.map((field) => (
          <Fragment key={field}>
            <dt className="text-slate-500">{fieldLabel(field)}</dt>
            <dd className="break-words text-slate-800">
              {field in previous && field in next ? (
                <>
                  <span className="text-slate-500">{show(field, previous[field])}</span> → {show(field, next[field])}
                </>
              ) : (
                show(field, field in next ? next[field] : previous[field])
              )}
            </dd>
          </Fragment>
        ))}
      </dl>
    </details>
  );
}

/** Platform audit entries, newest first, with what each one changed. */
export function AuditEntries({ entries }: { entries: AuditLogEntry[] }) {
  return (
    <ul className="divide-y divide-slate-100">
      {entries.map((entry) => (
        <li key={entry.id} className="px-5 py-3">
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
            <p className="text-sm text-slate-900">
              <span className="font-medium">{AUDIT_ACTION_LABELS[entry.action]}</span>
              {(entry.target_type === 'PLAN' || entry.organization) && (
                <>
                  {' · '}
                  <Target entry={entry} />
                </>
              )}
            </p>
            <time dateTime={entry.created_at} className="text-xs text-slate-500">
              {formatDateTime(entry.created_at)}
            </time>
          </div>
          <p className="text-xs text-slate-500">
            {entry.actor ? `By ${fullName(entry.actor)} (${entry.actor.email})` : 'Automatic change, or by a deleted account'}
          </p>
          <Changes entry={entry} />
        </li>
      ))}
    </ul>
  );
}
