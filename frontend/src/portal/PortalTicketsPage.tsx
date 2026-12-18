import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Inbox } from 'lucide-react';
import { Link, useSearchParams } from 'react-router';

import { listMyTickets } from '@/api/portal';
import type { TicketStatus } from '@/api/types';
import { PageHeader } from '@/components/layout/PageHeader';
import { StatusBadge } from '@/components/tickets/TicketBadges';
import { EmptyState, PageLoader, QueryError } from '@/components/ui/Feedback';
import { SelectField } from '@/components/ui/Field';
import { Pagination } from '@/components/ui/Pagination';
import { buttonStyles } from '@/components/ui/styles';
import { formatDate, formatRelative } from '@/lib/format';
import { CUSTOMER_STATUS_LABELS, TICKET_STATUSES } from '@/lib/labels';

import { StaffAccountNotice } from './StaffAccountNotice';
import { portalKeys, usePortal } from './context';

export default function PortalTicketsPage() {
  const { access, path } = usePortal();
  return (
    <>
      <PageHeader
        title="My tickets"
        description="Your requests and their current status, most recently active first."
        actions={
          access !== 'staff' && (
            <Link to={path('/tickets/new')} className={buttonStyles('primary')}>
              New ticket
            </Link>
          )
        }
      />
      {access === 'checking' ? (
        <PageLoader />
      ) : access === 'staff' ? (
        <StaffAccountNotice />
      ) : access === 'customer' ? (
        <TicketList />
      ) : (
        <div className="rounded-xl border border-slate-200 bg-white">
          <EmptyState title="No tickets yet" description="Your tickets will appear here after you send your first request." />
        </div>
      )}
    </>
  );
}

function TicketList() {
  const { slug, path } = usePortal();
  const [params, setParams] = useSearchParams();
  const requested = params.get('status') as TicketStatus | null;
  const status = requested && TICKET_STATUSES.includes(requested) ? requested : undefined;
  const pageParam = Number(params.get('page'));
  const page = Number.isInteger(pageParam) && pageParam > 0 ? pageParam : 1;
  const filters = { status, page };
  const tickets = useQuery({
    queryKey: portalKeys.ticketList(slug, filters),
    queryFn: () => listMyTickets(slug, filters),
    placeholderData: keepPreviousData,
  });

  function update(next: { status?: string; page?: number }) {
    setParams(
      (current) => {
        const params = new URLSearchParams(current);
        if ('status' in next) {
          if (next.status) params.set('status', next.status);
          else params.delete('status');
          params.delete('page');
        }
        if (next.page) params.set('page', String(next.page));
        return params;
      },
      { replace: true },
    );
  }

  return (
    <div className="space-y-4">
      <SelectField
        label="Status"
        hideLabel
        className="sm:w-64"
        value={status ?? ''}
        onChange={(event) => update({ status: event.target.value })}
      >
        <option value="">All statuses</option>
        {TICKET_STATUSES.map((option) => (
          <option key={option} value={option}>
            {CUSTOMER_STATUS_LABELS[option]}
          </option>
        ))}
      </SelectField>

      {tickets.isPending ? (
        <PageLoader />
      ) : tickets.isError ? (
        <QueryError error={tickets.error} onRetry={() => void tickets.refetch()} />
      ) : tickets.data.results.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white">
          <EmptyState icon={Inbox} title={status ? 'No tickets with this status' : 'No tickets yet'} />
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <ul className="divide-y divide-slate-100">
            {tickets.data.results.map((ticket) => (
              <li key={ticket.number}>
                <Link
                  to={path(`/tickets/${ticket.number}`)}
                  className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3 hover:bg-slate-50"
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-slate-900">
                      <span className="text-slate-400">#{ticket.number}</span> {ticket.subject}
                    </p>
                    <p className="text-xs text-slate-500">
                      {ticket.category ? `${ticket.category.name} · ` : ''}Opened {formatDate(ticket.created_at)}
                    </p>
                  </div>
                  <StatusBadge status={ticket.status} forCustomer />
                  <span className="w-28 text-right text-xs text-slate-500">Updated {formatRelative(ticket.updated_at)}</span>
                </Link>
              </li>
            ))}
          </ul>
          <div className="border-t border-slate-100 px-4 py-3">
            <Pagination
              page={page}
              count={tickets.data.count}
              noun={tickets.data.count === 1 ? 'ticket' : 'tickets'}
              onPageChange={(next) => update({ page: next })}
            />
          </div>
        </div>
      )}
    </div>
  );
}
