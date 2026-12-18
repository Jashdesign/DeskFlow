import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft } from 'lucide-react';
import { type ReactNode, useState } from 'react';
import { Link, useParams } from 'react-router';

import { errorStatus, toApiError } from '@/api/errors';
import { addMyComment, downloadMyAttachment, getMyTicket, setMyTicketOpen } from '@/api/portal';
import type { CustomerTicket } from '@/api/types';
import { useAuth } from '@/auth/context';
import { PageHeader } from '@/components/layout/PageHeader';
import { AttachmentList } from '@/components/tickets/AttachmentList';
import { Message } from '@/components/tickets/Message';
import { ReplyComposer } from '@/components/tickets/ReplyComposer';
import { StatusBadge } from '@/components/tickets/TicketBadges';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { ConfirmDialog } from '@/components/ui/Dialog';
import { EmptyState, PageLoader, QueryError } from '@/components/ui/Feedback';
import { buttonStyles } from '@/components/ui/styles';
import { useToast } from '@/components/ui/toast';
import { formatDateTime, fullName } from '@/lib/format';

import { portalKeys, usePortal } from './context';

export default function PortalTicketPage() {
  const { ticketNumber = '' } = useParams();
  const number = Number(ticketNumber);
  const valid = Number.isInteger(number) && number > 0;
  const { slug, path } = usePortal();
  const ticket = useQuery({
    queryKey: portalKeys.ticket(slug, number),
    queryFn: () => getMyTicket(slug, number),
    enabled: valid,
  });

  const backLink = (
    <Link to={path('/tickets')} className="inline-flex items-center gap-1 font-medium text-slate-500 hover:text-slate-800">
      <ArrowLeft className="size-4" aria-hidden />
      My tickets
    </Link>
  );

  // Someone else's ticket is a 404 too: the API doesn't reveal that it exists.
  if (!valid || errorStatus(ticket.error) === 404) {
    return (
      <>
        <PageHeader title="Ticket not found" eyebrow={backLink} />
        <EmptyState
          title="We couldn't find this ticket"
          description="Check the link, or make sure you're signed in with the account that opened the ticket."
        />
      </>
    );
  }
  if (ticket.isPending) return <PageLoader />;
  if (ticket.isError) return <QueryError error={ticket.error} onRetry={() => void ticket.refetch()} />;
  return <TicketConversation ticket={ticket.data} backLink={backLink} />;
}

function TicketConversation({ ticket, backLink }: { ticket: CustomerTicket; backLink: ReactNode }) {
  const { slug, path } = usePortal();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [closing, setClosing] = useState(false);
  const download = (attachment: { id: number }) => downloadMyAttachment(slug, ticket.number, attachment.id);
  const refresh = () => queryClient.invalidateQueries({ queryKey: portalKeys.tickets(slug) });

  const reply = useMutation({
    mutationFn: ({ body, files }: { body: string; files: File[] }) => addMyComment(slug, ticket.number, { body, files }),
    onSuccess: () => {
      toast.success('Your reply was sent.');
      void refresh();
    },
  });
  const setOpen = useMutation({
    mutationFn: (open: boolean) => setMyTicketOpen(slug, ticket.number, open),
    onSuccess: (_, open) => {
      setClosing(false);
      toast.success(open ? 'The ticket was reopened.' : 'The ticket was closed.');
      void refresh();
    },
    onError: (error, open) => {
      if (open) toast.error(toApiError(error).message);
    },
  });

  const closed = ticket.status === 'CLOSED';
  const you = user ? fullName(user) : 'You';

  return (
    <>
      <PageHeader
        eyebrow={backLink}
        title={`#${ticket.number} ${ticket.subject}`}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <StatusBadge status={ticket.status} forCustomer />
            {ticket.category && <Badge>{ticket.category.name}</Badge>}
            <span>Opened {formatDateTime(ticket.created_at)}</span>
          </span>
        }
        actions={
          <>
            {ticket.status === 'RESOLVED' && (
              <Button variant="secondary" loading={setOpen.isPending && setOpen.variables} onClick={() => setOpen.mutate(true)}>
                Reopen ticket
              </Button>
            )}
            {!closed && (
              <Button
                variant="secondary"
                onClick={() => {
                  setOpen.reset();
                  setClosing(true);
                }}
              >
                Close ticket
              </Button>
            )}
          </>
        }
      />

      <div className="space-y-4">
        {ticket.status === 'WAITING_ON_CUSTOMER' && (
          <Alert tone="warning">The support team is waiting for your reply.</Alert>
        )}
        {ticket.status === 'RESOLVED' && (
          <Alert tone="success">
            The support team marked this ticket as resolved. Reply if you still need help, or close it if you're done.
          </Alert>
        )}
        <Message author={you} createdAt={ticket.created_at} body={ticket.description}>
          <AttachmentList attachments={ticket.attachments} download={download} />
        </Message>
        {ticket.comments.map((comment) => (
          <Message
            key={comment.id}
            author={comment.author_name}
            createdAt={comment.created_at}
            body={comment.body}
            badge={comment.from_support ? <Badge tone="brand">Support team</Badge> : undefined}
          >
            <AttachmentList attachments={comment.attachments} download={download} />
          </Message>
        ))}
        {closed ? (
          <Alert tone="info" title="This ticket is closed">
            <p>Closed tickets can't receive replies. If you need more help, please open a new ticket.</p>
            <Link to={path('/tickets/new')} className={buttonStyles('secondary', 'sm', 'mt-3')}>
              New ticket
            </Link>
          </Alert>
        ) : (
          <ReplyComposer onSubmit={(value) => reply.mutateAsync(value)} />
        )}
      </div>

      {closing && (
        <ConfirmDialog
          open
          title="Close this ticket?"
          description="Close it if you don't need more help. Closed tickets can't be reopened or replied to; you can always open a new ticket."
          confirmLabel="Close ticket"
          pending={setOpen.isPending}
          error={setOpen.isError ? toApiError(setOpen.error).message : null}
          onConfirm={() => setOpen.mutate(false)}
          onClose={() => setClosing(false)}
        />
      )}
    </>
  );
}
