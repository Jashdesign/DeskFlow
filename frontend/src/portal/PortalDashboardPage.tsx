import { useQueries, useQuery } from '@tanstack/react-query';
import { ArrowRight, CheckCircle2, CircleDot, Hourglass, Inbox, type LucideIcon } from 'lucide-react';
import { Link } from 'react-router';

import { listMyTickets } from '@/api/portal';
import type { TicketStatus } from '@/api/types';
import { useAuth } from '@/auth/context';
import { PageHeader } from '@/components/layout/PageHeader';
import { StatusBadge } from '@/components/tickets/TicketBadges';
import { Card } from '@/components/ui/Card';
import { EmptyState, PageLoader, QueryError, Spinner } from '@/components/ui/Feedback';
import { buttonStyles } from '@/components/ui/styles';
import { formatRelative } from '@/lib/format';
import { CUSTOMER_STATUS_LABELS } from '@/lib/labels';

import { StaffAccountNotice } from './StaffAccountNotice';
import { portalKeys, usePortal } from './context';

const COUNTED: { status: TicketStatus; icon: LucideIcon }[] = [
  { status: 'OPEN', icon: Inbox },
  { status: 'IN_PROGRESS', icon: CircleDot },
  { status: 'WAITING_ON_CUSTOMER', icon: Hourglass },
  { status: 'RESOLVED', icon: CheckCircle2 },
];

export default function PortalDashboardPage() {
  const { organization, access, path } = usePortal();
  const { user } = useAuth();

  const newTicket = (
    <Link to={path('/tickets/new')} className={buttonStyles('primary')}>
      New ticket
    </Link>
  );
  const header = (
    <PageHeader
      title="Overview"
      description={`Welcome${user?.first_name ? `, ${user.first_name}` : ''}. Here are your requests to ${organization.name}.`}
      actions={access === 'staff' ? undefined : newTicket}
    />
  );

  if (access === 'checking') return <PageLoader />;
  if (access === 'staff') {
    return (
      <>
        {header}
        <StaffAccountNotice />
      </>
    );
  }
  if (access !== 'customer') {
    return (
      <>
        {header}
        <Card>
          <EmptyState
            title={`You haven't contacted ${organization.name} yet`}
            description="Your tickets will appear here after you send your first request."
            action={newTicket}
          />
        </Card>
      </>
    );
  }
  return (
    <>
      {header}
      <CustomerOverview />
    </>
  );
}

function CustomerOverview() {
  const { slug, path } = usePortal();
  // Each count is the `count` of a filtered list of the customer's own tickets.
  const counts = useQueries({
    queries: COUNTED.map(({ status }) => ({
      queryKey: portalKeys.ticketList(slug, { status, page: 1 }),
      queryFn: () => listMyTickets(slug, { status, page: 1 }),
    })),
  });
  const recent = useQuery({
    queryKey: portalKeys.ticketList(slug, { page: 1 }),
    queryFn: () => listMyTickets(slug, { page: 1 }),
  });

  return (
    <div className="space-y-6">
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {COUNTED.map(({ status, icon: Icon }, index) => {
          const count = counts[index];
          return (
            <li key={status}>
              <Link
                to={`${path('/tickets')}?status=${status}`}
                className="block rounded-xl border border-slate-200 bg-surface p-4 shadow-sm hover:border-brand-300"
              >
                <div className="flex items-center justify-between text-sm text-slate-500">
                  {CUSTOMER_STATUS_LABELS[status]}
                  <Icon className="size-4" aria-hidden />
                </div>
                <p className="mt-2 text-2xl font-semibold text-slate-900">
                  {count?.isPending ? (
                    <Spinner label="Loading" className="text-base" />
                  ) : count?.isError ? (
                    <span className="text-sm font-normal text-red-700">Couldn't load</span>
                  ) : (
                    count?.data.count
                  )}
                </p>
              </Link>
            </li>
          );
        })}
      </ul>

      <Card
        title="Recent tickets"
        actions={
          <Link to={path('/tickets')} className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline">
            All tickets
            <ArrowRight className="size-4" aria-hidden />
          </Link>
        }
        bodyClassName="p-0"
      >
        {recent.isPending ? (
          <PageLoader />
        ) : recent.isError ? (
          <div className="p-5">
            <QueryError error={recent.error} onRetry={() => void recent.refetch()} />
          </div>
        ) : recent.data.results.length === 0 ? (
          <EmptyState title="No tickets yet" />
        ) : (
          <ul className="divide-y divide-slate-100">
            {recent.data.results.slice(0, 5).map((ticket) => (
              <li key={ticket.number}>
                <Link
                  to={path(`/tickets/${ticket.number}`)}
                  className="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-3 hover:bg-slate-50"
                >
                  <span className="min-w-0 basis-full truncate text-sm font-medium text-slate-900 sm:flex-1">
                    <span className="text-slate-500">#{ticket.number}</span> {ticket.subject}
                  </span>
                  <StatusBadge status={ticket.status} forCustomer />
                  <span className="text-xs text-slate-500">{formatRelative(ticket.updated_at)}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
