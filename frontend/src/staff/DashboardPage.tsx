import { useQueries, useQuery } from '@tanstack/react-query';
import { ArrowRight, CircleDot, Clock, Hourglass, Inbox, UserCheck, UserX, type LucideIcon } from 'lucide-react';
import { Link } from 'react-router';

import { type StaffTicketFilters, listStaffTickets } from '@/api/tickets';
import type { StaffTicketSummary } from '@/api/types';
import { useAuth } from '@/auth/context';
import { PageHeader } from '@/components/layout/PageHeader';
import { StatusBadge } from '@/components/tickets/TicketBadges';
import { Card } from '@/components/ui/Card';
import { EmptyState, QueryError, Spinner } from '@/components/ui/Feedback';
import { buttonStyles } from '@/components/ui/styles';
import { formatRelative, fullName } from '@/lib/format';

import { useStaff } from './context';
import { staffKeys } from './queries';

interface CountCard {
  label: string;
  icon: LucideIcon;
  filters: StaffTicketFilters;
  /** The same filters as ticket-list URL parameters. */
  query: string;
}

export default function DashboardPage() {
  const { slug, membership, isAdmin, path } = useStaff();
  const { user } = useAuth();

  const cards: CountCard[] = [
    { label: 'Open', icon: Inbox, filters: { status: 'OPEN' }, query: 'status=OPEN' },
    { label: 'In progress', icon: CircleDot, filters: { status: 'IN_PROGRESS' }, query: 'status=IN_PROGRESS' },
    {
      label: 'Waiting on customer',
      icon: Hourglass,
      filters: { status: 'WAITING_ON_CUSTOMER' },
      query: 'status=WAITING_ON_CUSTOMER',
    },
    {
      label: 'Open and unassigned',
      icon: UserX,
      filters: { status: 'OPEN', unassigned: true },
      query: 'status=OPEN&assignee=unassigned',
    },
    {
      label: 'Open and assigned to you',
      icon: UserCheck,
      filters: { status: 'OPEN', assigned_to: membership.id },
      query: 'status=OPEN&assignee=me',
    },
    {
      label: 'In progress and assigned to you',
      icon: Clock,
      filters: { status: 'IN_PROGRESS', assigned_to: membership.id },
      query: 'status=IN_PROGRESS&assignee=me',
    },
  ];

  // Each count is the `count` of a filtered list request: real numbers from the API.
  const counts = useQueries({
    queries: cards.map((card) => ({
      queryKey: staffKeys.ticketList(slug, { ...card.filters, page: 1 }),
      queryFn: () => listStaffTickets(slug, { ...card.filters, page: 1 }),
    })),
  });
  const recent = useQuery({
    queryKey: staffKeys.ticketList(slug, { page: 1 }),
    queryFn: () => listStaffTickets(slug, { page: 1 }),
  });
  // "Your queue" lists the first pages of the two "assigned to you" counts.
  const assignedToYou = counts.filter((_, index) => cards[index]?.filters.assigned_to !== undefined);
  const queueError = assignedToYou.find((query) => query.isError)?.error;
  const queue = assignedToYou
    .flatMap((query) => query.data?.results ?? [])
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at))
    .slice(0, 5);

  return (
    <>
      <PageHeader
        title="Dashboard"
        description={`Welcome back${user?.first_name ? `, ${user.first_name}` : ''}. Here's how tickets at ${membership.organization.name} stand.`}
        actions={
          <Link to={path('/tickets')} className={buttonStyles('primary')}>
            View all tickets
          </Link>
        }
      />

      <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" aria-label="Ticket counts">
        {cards.map((card, index) => {
          const result = counts[index];
          const Icon = card.icon;
          return (
            <li key={card.label}>
              <Link
                to={`${path('/tickets')}?${card.query}`}
                className="flex items-center gap-4 rounded-xl border border-slate-200 bg-surface p-5 shadow-sm transition-colors hover:border-brand-300"
              >
                <span className="flex size-11 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                  <Icon className="size-5" aria-hidden />
                </span>
                <span className="min-w-0">
                  <span className="block text-sm text-slate-500">{card.label}</span>
                  <span className="block text-2xl font-semibold text-slate-900">
                    {result?.data ? result.data.count : result?.isError ? '—' : '…'}
                    {result?.isError && <span className="sr-only">Count unavailable</span>}
                  </span>
                </span>
              </Link>
            </li>
          );
        })}
      </ul>

      <div className="mt-8 grid gap-6 lg:grid-cols-3">
        <Card
          className="lg:col-span-2"
          title="Recently updated"
          actions={
            <Link to={path('/tickets')} className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline">
              All tickets <ArrowRight className="size-4" aria-hidden />
            </Link>
          }
          bodyClassName="p-0"
        >
          {recent.isPending && <Spinner className="px-5 py-6" />}
          {recent.isError && (
            <div className="p-5">
              <QueryError error={recent.error} onRetry={() => void recent.refetch()} />
            </div>
          )}
          {recent.data?.results.length === 0 && (
            <EmptyState title="No tickets yet" description="Tickets from your customer portal will appear here." />
          )}
          {recent.data && recent.data.results.length > 0 && <TicketRows tickets={recent.data.results.slice(0, 8)} />}
        </Card>

        {isAdmin ? (
          <Card title="Set up your workspace" description="Company Admin tasks">
            <ul className="space-y-3 text-sm">
              <li>
                <Link to={path('/team')} className="font-medium text-brand-700 hover:underline">
                  Invite your team
                </Link>
                <p className="text-slate-500">Add Company Admins and Support Agents by email.</p>
              </li>
              <li>
                <Link to={path('/categories')} className="font-medium text-brand-700 hover:underline">
                  Organize ticket categories
                </Link>
                <p className="text-slate-500">Customers choose one when they open a ticket.</p>
              </li>
              <li>
                <Link to={path('/settings/automation')} className="font-medium text-brand-700 hover:underline">
                  Configure automation
                </Link>
                <p className="text-slate-500">Assignment rules, response targets, reminders and auto-close.</p>
              </li>
            </ul>
          </Card>
        ) : (
          <Card
            title="Your queue"
            description="Open and in progress, assigned to you"
            actions={
              <Link
                to={`${path('/tickets')}?assignee=me`}
                className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"
              >
                All yours <ArrowRight className="size-4" aria-hidden />
              </Link>
            }
            bodyClassName="p-0"
          >
            {queueError ? (
              <div className="p-5">
                <QueryError error={queueError} onRetry={() => assignedToYou.forEach((query) => void query.refetch())} />
              </div>
            ) : assignedToYou.some((query) => query.isPending) ? (
              <Spinner className="px-5 py-6" />
            ) : queue.length === 0 ? (
              <EmptyState
                title="Nothing assigned to you"
                description={
                  <>
                    Pick up a ticket from the{' '}
                    <Link to={`${path('/tickets')}?status=OPEN&assignee=unassigned`} className="font-medium text-brand-700 hover:underline">
                      unassigned queue
                    </Link>
                    .
                  </>
                }
              />
            ) : (
              <TicketRows tickets={queue} />
            )}
          </Card>
        )}
      </div>
    </>
  );
}

function TicketRows({ tickets }: { tickets: StaffTicketSummary[] }) {
  const { path } = useStaff();
  return (
    <ul className="divide-y divide-slate-100">
      {tickets.map((ticket) => (
        <li key={ticket.number}>
          <Link
            to={path(`/tickets/${ticket.number}`)}
            className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 hover:bg-slate-50"
          >
            <span className="min-w-0">
              <span className="block truncate text-sm font-medium text-slate-900">
                <span className="text-slate-500">#{ticket.number}</span> {ticket.subject}
              </span>
              <span className="block text-xs text-slate-500">
                {fullName(ticket.customer)} · updated {formatRelative(ticket.updated_at)}
              </span>
            </span>
            <StatusBadge status={ticket.status} />
          </Link>
        </li>
      ))}
    </ul>
  );
}
