import { api } from './client';
import { multipart, portalPath, queryParams } from './request';
import type {
  CustomerComment,
  CustomerTicket,
  CustomerTicketSummary,
  Detail,
  Paginated,
  TicketStatus,
  VisitorRequest,
} from './types';

export async function listMyTickets(slug: string, filters: { status?: TicketStatus; page?: number } = {}) {
  const { data } = await api.get<Paginated<CustomerTicketSummary>>(`${portalPath(slug)}/tickets/`, {
    params: queryParams({ ...filters }),
  });
  return data;
}

export async function getMyTicket(slug: string, ticketNumber: number) {
  const { data } = await api.get<CustomerTicket>(`${portalPath(slug)}/tickets/${ticketNumber}/`);
  return data;
}

export async function createMyTicket(
  slug: string,
  ticket: { subject: string; description: string; category: number | null; files: File[] },
) {
  const { data } = await api.post<CustomerTicket>(
    `${portalPath(slug)}/tickets/`,
    multipart({ subject: ticket.subject, description: ticket.description, category: ticket.category }, ticket.files),
  );
  return data;
}

export async function setMyTicketOpen(slug: string, ticketNumber: number, open: boolean) {
  const action = open ? 'reopen' : 'close';
  const { data } = await api.post<CustomerTicketSummary>(`${portalPath(slug)}/tickets/${ticketNumber}/${action}/`);
  return data;
}

export async function addMyComment(slug: string, ticketNumber: number, comment: { body: string; files: File[] }) {
  const { data } = await api.post<CustomerComment>(
    `${portalPath(slug)}/tickets/${ticketNumber}/comments/`,
    multipart({ body: comment.body }, comment.files),
  );
  return data;
}

export async function downloadMyAttachment(slug: string, ticketNumber: number, attachmentId: number) {
  const { data } = await api.get<Blob>(`${portalPath(slug)}/tickets/${ticketNumber}/attachments/${attachmentId}/`, {
    responseType: 'blob',
  });
  return data;
}

/** A visitor's request; the ticket is created once they confirm it from their email. */
export async function submitVisitorRequest(slug: string, body: VisitorRequest) {
  const { data } = await api.post<Detail>(`${portalPath(slug)}/ticket-submissions/`, body, { anonymous: true });
  return data;
}

/**
 * Without a password the signed-in account confirms. With one a new account
 * is created, and no token is sent.
 */
/** Resolves to true while the request can still be confirmed; otherwise fails with the reason (400). */
export async function checkVisitorRequest(slug: string, token: string) {
  await api.post(`${portalPath(slug)}/ticket-submissions/check/`, { token }, { anonymous: true });
  return true;
}

export async function confirmVisitorRequest(
  slug: string,
  token: string,
  newAccount?: { password: string; confirm_password: string },
) {
  const { data } = await api.post<CustomerTicket>(
    `${portalPath(slug)}/ticket-submissions/confirm/`,
    { token, ...newAccount },
    { anonymous: Boolean(newAccount) },
  );
  return data;
}
