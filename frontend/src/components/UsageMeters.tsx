import { AlertTriangle, Check, Minus } from 'lucide-react';
import type { ReactNode } from 'react';

import type { LimitUsage, Usage } from '@/api/types';
import { cx } from '@/lib/cx';
import { formatFileSize } from '@/lib/format';

// The track is a lighter step of the fill's colour, so the level reads across the whole bar.
const LEVELS = {
  normal: { track: 'bg-brand-100', fill: 'bg-brand-600' },
  high: { track: 'bg-amber-100', fill: 'bg-amber-500' },
  full: { track: 'bg-red-100', fill: 'bg-red-600' },
};

interface MeterProps {
  label: string;
  usage: LimitUsage;
  format?: (value: number) => string;
  note?: ReactNode;
}

function Meter({ label, usage: { used, limit }, format = String, note }: MeterProps) {
  let figure = `${format(used)} used · unlimited`;
  if (limit === 0) figure = `${format(used)} used · none included`;
  else if (limit !== null) figure = `${format(used)} of ${format(limit)}`;
  const level = !limit ? null : used >= limit ? 'full' : used >= limit * 0.8 ? 'high' : 'normal';

  return (
    <li className="py-3 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-sm">
        <span className="font-medium text-slate-800">{label}</span>
        <span className="text-slate-600">{figure}</span>
      </div>
      {level && limit && (
        <div
          role="meter"
          aria-label={label}
          aria-valuemin={0}
          aria-valuemax={limit}
          aria-valuenow={Math.min(used, limit)}
          aria-valuetext={figure}
          className={cx('mt-2 h-2 overflow-hidden rounded-full', LEVELS[level].track)}
        >
          <div className={cx('h-full rounded-full', LEVELS[level].fill)} style={{ width: `${Math.min(100, (used / limit) * 100)}%` }} />
        </div>
      )}
      {level === 'full' && (
        <p className="mt-1.5 flex items-center gap-1 text-xs font-medium text-red-700">
          <AlertTriangle className="size-3.5" aria-hidden />
          Limit reached
        </p>
      )}
      {level === 'high' && <p className="mt-1.5 text-xs font-medium text-amber-800">Close to the limit</p>}
      {note && <p className="mt-1.5 text-xs text-slate-500">{note}</p>}
    </li>
  );
}

/** Usage against the plan's limits, from the API's usage endpoint. */
export function UsageMeters({ usage }: { usage: Usage }) {
  const pending = usage.staff_members.pending_invitations;
  return (
    <ul className="divide-y divide-slate-100">
      <Meter
        label="Active staff members"
        usage={usage.staff_members}
        note={
          pending > 0 &&
          `${pending} pending ${pending === 1 ? 'invitation also counts' : 'invitations also count'} when inviting.`
        }
      />
      <Meter label="Tickets this month" usage={usage.monthly_tickets} note="Counted per calendar month (UTC)." />
      <Meter label="File storage" usage={usage.storage_bytes} format={formatFileSize} />
    </ul>
  );
}

export function PlanFeatures({ features }: { features: Usage['features'] }) {
  const rows: [string, boolean][] = [
    ['File attachments', features.attachments],
    ['Automation: assignment rules, reminders and auto-close', features.automation],
    ['SLA targets and escalation', features.sla],
  ];
  return (
    <ul className="space-y-2 text-sm">
      {rows.map(([label, included]) => (
        <li key={label} className="flex items-start gap-2">
          {included ? (
            <Check className="mt-0.5 size-4 shrink-0 text-emerald-600" aria-hidden />
          ) : (
            <Minus className="mt-0.5 size-4 shrink-0 text-slate-400" aria-hidden />
          )}
          <span className={included ? 'text-slate-800' : 'text-slate-500'}>
            {label}
            <span className="text-slate-500">{included ? ' — included' : ' — not included'}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}
