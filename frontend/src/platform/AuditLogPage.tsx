import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { ScrollText, X } from 'lucide-react';

import { type AuditLogFilters, listAuditLogs } from '@/api/platform';
import type { AuditAction } from '@/api/types';
import { PageHeader } from '@/components/layout/PageHeader';
import { Button } from '@/components/ui/Button';
import { EmptyState, PageLoader, QueryError } from '@/components/ui/Feedback';
import { SelectField, TextField } from '@/components/ui/Field';
import { Pagination } from '@/components/ui/Pagination';
import { AUDIT_ACTIONS, AUDIT_ACTION_LABELS } from '@/lib/labels';

import { AuditEntries } from './AuditEntries';
import { platformKeys, positiveInt, startOfUtcDay, useUrlFilters } from './context';

const DAY = /^\d{4}-\d{2}-\d{2}$/;

function nextUtcDay(day: string) {
  const next = new Date(startOfUtcDay(day));
  next.setUTCDate(next.getUTCDate() + 1);
  return next.toISOString();
}

function readFilters(params: URLSearchParams): AuditLogFilters {
  const action = params.get('action') as AuditAction | null;
  const from = params.get('from') ?? '';
  const to = params.get('to') ?? '';
  return {
    action: action && AUDIT_ACTIONS.includes(action) ? action : undefined,
    organization: positiveInt(params.get('organization')),
    created_after: DAY.test(from) ? startOfUtcDay(from) : undefined,
    // Up to the end of the chosen day.
    created_before: DAY.test(to) ? nextUtcDay(to) : undefined,
    page: positiveInt(params.get('page')) ?? 1,
  };
}

export default function AuditLogPage() {
  const [params, update] = useUrlFilters();
  const filters = readFilters(params);
  const from = params.get('from') ?? '';
  const to = params.get('to') ?? '';
  // Days are YYYY-MM-DD, so they compare as text. Reversed dates are a typing
  // mistake to point out, not a request to send.
  const datesReversed = DAY.test(from) && DAY.test(to) && to < from;
  const entries = useQuery({
    queryKey: [...platformKeys.auditLogs, filters],
    queryFn: () => listAuditLogs(filters),
    placeholderData: keepPreviousData,
    enabled: !datesReversed,
  });
  const filtered = ['action', 'organization', 'from', 'to'].some((key) => params.get(key));
  const organizationName = entries.data?.results.find((entry) => entry.organization?.id === filters.organization)
    ?.organization?.name;

  return (
    <>
      <PageHeader
        title="Audit log"
        description="Every change Platform Admins make to organizations, plans and subscriptions. Entries can't be edited or deleted."
      />

      <div className="mb-4 grid gap-3 rounded-xl border border-slate-200 bg-surface p-4 shadow-sm sm:grid-cols-3">
        <SelectField label="Action" value={filters.action ?? ''} onChange={(event) => update({ action: event.target.value })}>
          <option value="">All actions</option>
          {AUDIT_ACTIONS.map((action) => (
            <option key={action} value={action}>
              {AUDIT_ACTION_LABELS[action]}
            </option>
          ))}
        </SelectField>
        <TextField
          label="From (UTC)"
          type="date"
          value={from}
          onChange={(event) => update({ from: event.target.value })}
        />
        <TextField
          label="To (UTC)"
          type="date"
          value={to}
          error={datesReversed ? 'Choose a day on or after the From date.' : undefined}
          onChange={(event) => update({ to: event.target.value })}
        />
        {filters.organization && (
          <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600 sm:col-span-3">
            <span>
              Only <strong className="text-slate-800">{organizationName ?? `organization #${filters.organization}`}</strong>
            </span>
            <Button variant="ghost" size="sm" onClick={() => update({ organization: '' })}>
              <X className="size-4" aria-hidden />
              All organizations
            </Button>
          </div>
        )}
      </div>

      {datesReversed ? (
        <div className="rounded-xl border border-slate-200 bg-surface">
          <EmptyState icon={ScrollText} title="Check the dates" description="Entries appear once the dates are in order." />
        </div>
      ) : entries.isPending ? (
        <PageLoader />
      ) : entries.isError ? (
        <QueryError error={entries.error} onRetry={() => void entries.refetch()} />
      ) : entries.data.results.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-surface">
          <EmptyState icon={ScrollText} title={filtered ? 'No entries match these filters' : 'No platform changes yet'} />
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-surface shadow-sm">
          <AuditEntries entries={entries.data.results} />
          <div className="border-t border-slate-100 px-4 py-3">
            <Pagination
              page={filters.page ?? 1}
              count={entries.data.count}
              noun={['entry', 'entries']}
              onPageChange={(page) => update({ page: page > 1 ? String(page) : '' })}
            />
          </div>
        </div>
      )}
    </>
  );
}
