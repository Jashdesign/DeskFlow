import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, History } from 'lucide-react';
import { type ReactNode, useState } from 'react';
import { Link, useParams } from 'react-router';

import { toApiError } from '@/api/errors';
import {
  addStaffComment,
  downloadStaffAttachment,
  getStaffTicket,
  listTicketHistory,
  updateStaffTicket,
} from '@/api/tickets';
import type { StaffTicket, StaffTicketChanges, TicketHistoryEntry, TicketPriority, TicketStatus } from '@/api/types';
import { PageHeader } from '@/components/layout/PageHeader';
import { AttachmentList } from '@/components/tickets/AttachmentList';
import { Message } from '@/components/tickets/Message';
import { type Reply, ReplyComposer } from '@/components/tickets/ReplyComposer';
import { PriorityBadge, StatusBadge } from '@/components/tickets/TicketBadges';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { EmptyState, PageLoader, QueryError, Spinner } from '@/components/ui/Feedback';
import { SelectField } from '@/components/ui/Field';
import { Pagination } from '@/components/ui/Pagination';
import { Tabs } from '@/components/ui/Tabs';
import { useToast } from '@/components/ui/toast';
import { formatDateTime, fullName } from '@/lib/format';
import { PRIORITY_LABELS, STATUS_LABELS, TICKET_PRIORITIES, TICKET_STATUSES } from '@/lib/labels';

import { useStaff } from './context';
import { staffKeys, useAllCategories, useAssignees } from './queries';

export default function TicketDetailPage() {
  const { ticketNumber = '' } = useParams();
  const number = Number(ticketNumber);
  const valid = Number.isInteger(number) && number > 0;
  const { slug, path } = useStaff();
  const ticket = useQuery({
    queryKey: staffKeys.ticket(slug, number),
    queryFn: () => getStaffTicket(slug, number),
    enabled: valid,
  });

  const backLink = (
    <Link to={path('/tickets')} className="inline-flex items-center gap-1 font-medium text-slate-500 hover:text-slate-800">
      <ArrowLeft className="size-4" aria-hidden />
      Tickets
    </Link>
  );

  if (!valid || (ticket.isError && toApiError(ticket.error).status === 404)) {
    return (
      <>
        <PageHeader title="Ticket not found" eyebrow={backLink} />
        <EmptyState title="This ticket doesn't exist in this workspace" description="Check the ticket number and try again." />
      </>
    );
  }
  if (ticket.isPending) return <PageLoader />;
  if (ticket.isError) return <QueryError error={ticket.error} onRetry={() => void ticket.refetch()} />;
  return <TicketView ticket={ticket.data} backLink={backLink} />;
}

function TicketView({ ticket, backLink }: { ticket: StaffTicket; backLink: ReactNode }) {
  const { slug } = useStaff();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [tab, setTab] = useState<'conversation' | 'history'>('conversation');
  const download = (attachment: { id: number }) => downloadStaffAttachment(slug, ticket.number, attachment.id);

  const reply = useMutation({
    mutationFn: ({ body, isInternal, files }: Reply) =>
      addStaffComment(slug, ticket.number, { body, is_internal: isInternal, files }),
    onSuccess: (_comment, { isInternal }) => {
      toast.success(isInternal ? 'Internal note added.' : 'Reply sent to the customer.');
      void queryClient.invalidateQueries({ queryKey: staffKeys.tickets(slug) });
    },
  });

  return (
    <>
      <PageHeader
        eyebrow={backLink}
        title={`#${ticket.number} ${ticket.subject}`}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <StatusBadge status={ticket.status} />
            <PriorityBadge priority={ticket.priority} />
            <span>
              Opened {formatDateTime(ticket.created_at)} by {fullName(ticket.customer)}
            </span>
          </span>
        }
      />
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="min-w-0 lg:col-span-2">
          <Tabs
            label="Ticket sections"
            value={tab}
            onChange={setTab}
            tabs={[
              { id: 'conversation', label: `Conversation (${ticket.comments.length + 1})` },
              { id: 'history', label: 'History' },
            ]}
          >
            {tab === 'conversation' ? (
              <div className="space-y-4">
                <Message
                  author={fullName(ticket.customer)}
                  createdAt={ticket.created_at}
                  body={ticket.description}
                  badge={<Badge>Customer</Badge>}
                >
                  <AttachmentList attachments={ticket.attachments} download={download} />
                </Message>
                {ticket.comments.map((comment) => (
                  <Message
                    key={comment.id}
                    author={fullName(comment.author)}
                    createdAt={comment.created_at}
                    body={comment.body}
                    internal={comment.is_internal}
                    badge={comment.author.id === ticket.customer.id ? <Badge>Customer</Badge> : undefined}
                  >
                    <AttachmentList attachments={comment.attachments} download={download} />
                  </Message>
                ))}
                {ticket.status === 'CLOSED' ? (
                  <p className="rounded-xl border border-dashed border-slate-300 px-4 py-3 text-sm text-slate-500">
                    This ticket is closed, so the customer can no longer reply to it. Change its status to reopen it.
                  </p>
                ) : null}
                <ReplyComposer allowInternal onSubmit={(value) => reply.mutateAsync(value)} />
              </div>
            ) : (
              <TicketHistory ticketNumber={ticket.number} />
            )}
          </Tabs>
        </div>
        <TicketSidebar ticket={ticket} />
      </div>
    </>
  );
}

function TicketSidebar({ ticket }: { ticket: StaffTicket }) {
  const { slug, membership } = useStaff();
  const queryClient = useQueryClient();
  const toast = useToast();
  const categories = useAllCategories(slug);
  const assignees = useAssignees(slug);

  const update = useMutation({
    mutationFn: (changes: StaffTicketChanges) => updateStaffTicket(slug, ticket.number, changes),
    onSuccess: (updated) => {
      queryClient.setQueryData(staffKeys.ticket(slug, ticket.number), updated);
      void queryClient.invalidateQueries({ queryKey: staffKeys.ticketLists(slug) });
      void queryClient.invalidateQueries({ queryKey: staffKeys.history(slug, ticket.number) });
      toast.success('Ticket updated.');
    },
    onError: (error) => toast.error(toApiError(error).message),
  });
  // While saving, the controls show the new value.
  const pending: StaffTicketChanges = (update.isPending ? update.variables : undefined) ?? {};
  const status = pending.status ?? ticket.status;
  const priority = pending.priority ?? ticket.priority;
  const categoryId = 'category' in pending ? pending.category : (ticket.category?.id ?? null);
  const assigneeId = 'assigned_to' in pending ? pending.assigned_to : (ticket.assigned_to?.id ?? null);
  // Inactive categories and former staff can't be chosen, but the current value stays visible.
  const categoryOptions = (categories.data ?? []).filter((category) => category.is_active || category.id === ticket.category?.id);
  const assigneeOptions = assignees.data ?? [];
  const currentAssigneeMissing = ticket.assigned_to && !assigneeOptions.some((member) => member.id === ticket.assigned_to?.id);

  return (
    <div className="space-y-6">
      <Card
        title="Details"
        actions={update.isPending ? <Spinner label="Saving…" /> : undefined}
      >
        <div className="space-y-4">
          <SelectField
            label="Status"
            value={status}
            disabled={update.isPending}
            onChange={(event) => update.mutate({ status: event.target.value as TicketStatus })}
          >
            {TICKET_STATUSES.map((option) => (
              <option key={option} value={option}>
                {STATUS_LABELS[option]}
              </option>
            ))}
          </SelectField>
          <SelectField
            label="Priority"
            value={priority}
            disabled={update.isPending}
            onChange={(event) => update.mutate({ priority: event.target.value as TicketPriority })}
          >
            {TICKET_PRIORITIES.map((option) => (
              <option key={option} value={option}>
                {PRIORITY_LABELS[option]}
              </option>
            ))}
          </SelectField>
          <SelectField
            label="Category"
            value={categoryId ? String(categoryId) : ''}
            disabled={update.isPending || categories.isPending}
            onChange={(event) => update.mutate({ category: event.target.value ? Number(event.target.value) : null })}
          >
            <option value="">No category</option>
            {categoryOptions.map((category) => (
              <option key={category.id} value={category.id}>
                {category.name}
                {category.is_active ? '' : ' (inactive)'}
              </option>
            ))}
          </SelectField>
          <div>
            <SelectField
              label="Assignee"
              value={assigneeId ? String(assigneeId) : ''}
              disabled={update.isPending || assignees.isPending}
              onChange={(event) => update.mutate({ assigned_to: event.target.value ? Number(event.target.value) : null })}
            >
              <option value="">Unassigned</option>
              {currentAssigneeMissing && ticket.assigned_to && (
                <option value={ticket.assigned_to.id}>{fullName(ticket.assigned_to)} (inactive)</option>
              )}
              {assigneeOptions.map((member) => (
                <option key={member.id} value={member.id}>
                  {fullName(member)}
                  {member.id === membership.id ? ' (you)' : ''}
                </option>
              ))}
            </SelectField>
            {ticket.assigned_to?.id !== membership.id && (
              <Button
                variant="ghost"
                size="sm"
                className="mt-2 -ml-2"
                disabled={update.isPending}
                onClick={() => update.mutate({ assigned_to: membership.id })}
              >
                Assign to me
              </Button>
            )}
          </div>
        </div>
      </Card>

      <Card title="Customer">
        <p className="text-sm font-medium text-slate-900">{fullName(ticket.customer)}</p>
        <a href={`mailto:${ticket.customer.email}`} className="text-sm break-all text-brand-700 hover:underline">
          {ticket.customer.email}
        </a>
      </Card>

      <Card title="Timeline">
        <dl className="space-y-2 text-sm">
          <div className="flex justify-between gap-4">
            <dt className="text-slate-500">Created</dt>
            <dd className="text-right text-slate-800">{formatDateTime(ticket.created_at)}</dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-slate-500">Last activity</dt>
            <dd className="text-right text-slate-800">{formatDateTime(ticket.updated_at)}</dd>
          </div>
        </dl>
      </Card>
    </div>
  );
}

function describeChange(entry: TicketHistoryEntry) {
  const status = (value: string) => STATUS_LABELS[value as TicketStatus] ?? value;
  const priority = (value: string) => PRIORITY_LABELS[value as TicketPriority] ?? value;
  switch (entry.event) {
    case 'CREATED':
      return 'opened the ticket';
    case 'STATUS_CHANGED':
      return `changed the status from ${status(entry.old_value)} to ${status(entry.new_value)}`;
    case 'PRIORITY_CHANGED':
      return `changed the priority from ${priority(entry.old_value)} to ${priority(entry.new_value)}`;
    case 'ASSIGNEE_CHANGED':
      if (!entry.new_value) return `unassigned ${entry.old_value}`;
      return entry.old_value
        ? `reassigned the ticket from ${entry.old_value} to ${entry.new_value}`
        : `assigned the ticket to ${entry.new_value}`;
    case 'CATEGORY_CHANGED':
      if (!entry.new_value) return `removed the category ${entry.old_value}`;
      return entry.old_value
        ? `changed the category from ${entry.old_value} to ${entry.new_value}`
        : `set the category to ${entry.new_value}`;
    default:
      return 'changed the ticket';
  }
}

function TicketHistory({ ticketNumber }: { ticketNumber: number }) {
  const { slug } = useStaff();
  const [page, setPage] = useState(1);
  const history = useQuery({
    queryKey: [...staffKeys.history(slug, ticketNumber), page],
    queryFn: () => listTicketHistory(slug, ticketNumber, page),
    placeholderData: keepPreviousData,
  });

  if (history.isPending) return <PageLoader />;
  if (history.isError) return <QueryError error={history.error} onRetry={() => void history.refetch()} />;
  if (history.data.results.length === 0) return <EmptyState icon={History} title="No changes recorded yet" />;

  return (
    <div className="space-y-4">
      <ol className="space-y-3">
        {history.data.results.map((entry) => (
          <li key={entry.id} className="flex gap-3 rounded-lg border border-slate-200 bg-surface px-4 py-3 text-sm">
            <History className="mt-0.5 size-4 shrink-0 text-slate-400" aria-hidden />
            <div>
              <p className="text-slate-800">
                <span className="font-medium">{entry.actor ? fullName(entry.actor) : 'DeskFlow automation'}</span>{' '}
                {describeChange(entry)}
              </p>
              <p className="text-xs text-slate-500">{formatDateTime(entry.created_at)}</p>
            </div>
          </li>
        ))}
      </ol>
      <Pagination page={page} count={history.data.count} onPageChange={setPage} noun={['change', 'changes']} />
    </div>
  );
}
