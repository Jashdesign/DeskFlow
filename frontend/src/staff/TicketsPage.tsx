import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { SearchX } from 'lucide-react';
import { Link, useSearchParams } from 'react-router';

import { type StaffTicketFilters, listStaffTickets } from '@/api/tickets';
import type { TicketPriority, TicketStatus } from '@/api/types';
import { PageHeader } from '@/components/layout/PageHeader';
import { PriorityBadge, StatusBadge } from '@/components/tickets/TicketBadges';
import { Button } from '@/components/ui/Button';
import { EmptyState, PageLoader, QueryError } from '@/components/ui/Feedback';
import { SelectField } from '@/components/ui/Field';
import { Pagination } from '@/components/ui/Pagination';
import { SearchInput } from '@/components/ui/SearchInput';
import { formatRelative, fullName } from '@/lib/format';
import { PRIORITY_LABELS, STATUS_LABELS, TICKET_PRIORITIES, TICKET_STATUSES } from '@/lib/labels';

import { useStaff } from './context';
import { staffKeys, useAllCategories, useAssignees } from './queries';

const FILTER_KEYS = ['search', 'status', 'priority', 'category', 'assignee'] as const;

function positiveInt(value: string | null) {
  const number = Number(value);
  return value && Number.isInteger(number) && number > 0 ? number : undefined;
}

/** Reads the filters from the URL, ignoring values the API wouldn't accept. */
function readFilters(params: URLSearchParams, myMembershipId: number) {
  const status = params.get('status') as TicketStatus | null;
  const priority = params.get('priority') as TicketPriority | null;
  const assignee = params.get('assignee') ?? '';
  const search = params.get('search') ?? '';
  const filters: StaffTicketFilters = {
    status: status && TICKET_STATUSES.includes(status) ? status : undefined,
    priority: priority && TICKET_PRIORITIES.includes(priority) ? priority : undefined,
    category: positiveInt(params.get('category')),
    search: search.trim() || undefined,
    page: positiveInt(params.get('page')) ?? 1,
  };
  if (assignee === 'unassigned') filters.unassigned = true;
  else if (assignee === 'me') filters.assigned_to = myMembershipId;
  else filters.assigned_to = positiveInt(assignee);
  return { filters, assignee, search };
}

export default function TicketsPage() {
  const { slug, membership, path } = useStaff();
  const [params, setParams] = useSearchParams();
  const { filters, assignee, search } = readFilters(params, membership.id);
  const categories = useAllCategories(slug);
  const assignees = useAssignees(slug);
  const tickets = useQuery({
    queryKey: staffKeys.ticketList(slug, filters),
    queryFn: () => listStaffTickets(slug, filters),
    placeholderData: keepPreviousData,
  });

  function update(changes: Partial<Record<(typeof FILTER_KEYS)[number] | 'page', string>>) {
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        // Any filter change starts again from the first page.
        if (!('page' in changes)) next.delete('page');
        for (const [key, value] of Object.entries(changes)) {
          if (value) next.set(key, value);
          else next.delete(key);
        }
        return next;
      },
      { replace: true },
    );
  }

  const filtered = FILTER_KEYS.some((key) => params.get(key));

  return (
    <>
      <PageHeader title="Tickets" description="All tickets in this workspace, most recently active first." />

      <div className="mb-4 grid gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-2 lg:grid-cols-6">
        <SearchInput
          className="sm:col-span-2"
          label="Search tickets"
          placeholder="Subject or customer"
          value={search}
          onSearch={(value) => update({ search: value })}
        />
        <SelectField label="Status" hideLabel value={filters.status ?? ''} onChange={(event) => update({ status: event.target.value })}>
          <option value="">All statuses</option>
          {TICKET_STATUSES.map((status) => (
            <option key={status} value={status}>
              {STATUS_LABELS[status]}
            </option>
          ))}
        </SelectField>
        <SelectField
          label="Priority"
          hideLabel
          value={filters.priority ?? ''}
          onChange={(event) => update({ priority: event.target.value })}
        >
          <option value="">All priorities</option>
          {TICKET_PRIORITIES.map((priority) => (
            <option key={priority} value={priority}>
              {PRIORITY_LABELS[priority]}
            </option>
          ))}
        </SelectField>
        <SelectField
          label="Category"
          hideLabel
          value={filters.category ? String(filters.category) : ''}
          onChange={(event) => update({ category: event.target.value })}
        >
          <option value="">All categories</option>
          {categories.data?.map((category) => (
            <option key={category.id} value={category.id}>
              {category.name}
              {category.is_active ? '' : ' (inactive)'}
            </option>
          ))}
        </SelectField>
        <SelectField label="Assignee" hideLabel value={assignee} onChange={(event) => update({ assignee: event.target.value })}>
          <option value="">Anyone</option>
          <option value="me">Assigned to me</option>
          <option value="unassigned">Unassigned</option>
          {assignees.data
            ?.filter((member) => member.id !== membership.id)
            .map((member) => (
              <option key={member.id} value={member.id}>
                {fullName(member)}
              </option>
            ))}
        </SelectField>
      </div>

      {filtered && (
        <div className="mb-4 flex justify-end">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => update({ search: '', status: '', priority: '', category: '', assignee: '' })}
          >
            Clear filters
          </Button>
        </div>
      )}

      {tickets.isPending ? (
        <PageLoader />
      ) : tickets.isError ? (
        <QueryError error={tickets.error} onRetry={() => void tickets.refetch()} />
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          {tickets.data.results.length === 0 ? (
            <EmptyState
              icon={SearchX}
              title={filtered ? 'No tickets match these filters' : 'No tickets yet'}
              description={
                filtered ? 'Try another search or clear the filters.' : 'Tickets from your customer portal will appear here.'
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-medium tracking-wide text-slate-500 uppercase">
                  <tr>
                    <th scope="col" className="px-4 py-3">
                      Ticket
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Status
                    </th>
                    <th scope="col" className="hidden px-4 py-3 md:table-cell">
                      Priority
                    </th>
                    <th scope="col" className="hidden px-4 py-3 lg:table-cell">
                      Category
                    </th>
                    <th scope="col" className="hidden px-4 py-3 md:table-cell">
                      Assignee
                    </th>
                    <th scope="col" className="hidden px-4 py-3 sm:table-cell">
                      Updated
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {tickets.data.results.map((ticket) => (
                    <tr key={ticket.number} className="hover:bg-slate-50">
                      <td className="max-w-md px-4 py-3">
                        <Link to={path(`/tickets/${ticket.number}`)} className="font-medium text-slate-900 hover:text-brand-700">
                          <span className="text-slate-400">#{ticket.number}</span> {ticket.subject}
                        </Link>
                        <p className="truncate text-xs text-slate-500">
                          {fullName(ticket.customer)} · {ticket.customer.email}
                        </p>
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge status={ticket.status} />
                      </td>
                      <td className="hidden px-4 py-3 md:table-cell">
                        <PriorityBadge priority={ticket.priority} />
                      </td>
                      <td className="hidden px-4 py-3 text-slate-600 lg:table-cell">{ticket.category?.name ?? '—'}</td>
                      <td className="hidden px-4 py-3 text-slate-600 md:table-cell">
                        {ticket.assigned_to ? fullName(ticket.assigned_to) : <span className="text-slate-400">Unassigned</span>}
                      </td>
                      <td className="hidden px-4 py-3 whitespace-nowrap text-slate-500 sm:table-cell">
                        {formatRelative(ticket.updated_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {tickets.data.count > 0 && (
            <div className="border-t border-slate-100 px-4 py-3">
              <Pagination
                page={filters.page ?? 1}
                count={tickets.data.count}
                noun={tickets.data.count === 1 ? 'ticket' : 'tickets'}
                onPageChange={(page) => update({ page: String(page) })}
              />
            </div>
          )}
        </div>
      )}
    </>
  );
}
