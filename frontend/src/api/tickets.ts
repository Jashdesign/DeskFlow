import { api } from './client';
import { multipart, organizationPath, portalPath, queryParams } from './request';
import type {
  Category,
  CategorySummary,
  Paginated,
  StaffComment,
  StaffTicket,
  StaffTicketChanges,
  StaffTicketSummary,
  TicketHistoryEntry,
  TicketPriority,
  TicketStatus,
} from './types';

export interface StaffTicketFilters {
  status?: TicketStatus;
  priority?: TicketPriority;
  category?: number;
  assigned_to?: number;
  unassigned?: boolean;
  search?: string;
  page?: number;
}

export async function listStaffTickets(slug: string, filters: StaffTicketFilters = {}) {
  const { data } = await api.get<Paginated<StaffTicketSummary>>(`${organizationPath(slug)}/tickets/`, {
    params: queryParams({ ...filters }),
  });
  return data;
}

export async function getStaffTicket(slug: string, ticketNumber: number) {
  const { data } = await api.get<StaffTicket>(`${organizationPath(slug)}/tickets/${ticketNumber}/`);
  return data;
}

export async function updateStaffTicket(slug: string, ticketNumber: number, changes: StaffTicketChanges) {
  const { data } = await api.patch<StaffTicket>(`${organizationPath(slug)}/tickets/${ticketNumber}/`, changes);
  return data;
}

export async function addStaffComment(
  slug: string,
  ticketNumber: number,
  comment: { body: string; is_internal: boolean; files: File[] },
) {
  const { data } = await api.post<StaffComment>(
    `${organizationPath(slug)}/tickets/${ticketNumber}/comments/`,
    multipart({ body: comment.body, is_internal: comment.is_internal }, comment.files),
  );
  return data;
}

export async function listTicketHistory(slug: string, ticketNumber: number, page = 1) {
  const { data } = await api.get<Paginated<TicketHistoryEntry>>(
    `${organizationPath(slug)}/tickets/${ticketNumber}/history/`,
    { params: { page } },
  );
  return data;
}

export async function downloadStaffAttachment(slug: string, ticketNumber: number, attachmentId: number) {
  const { data } = await api.get<Blob>(
    `${organizationPath(slug)}/tickets/${ticketNumber}/attachments/${attachmentId}/`,
    { responseType: 'blob' },
  );
  return data;
}

export async function listCategories(slug: string, page = 1) {
  const { data } = await api.get<Paginated<Category>>(`${organizationPath(slug)}/categories/`, {
    params: { page },
  });
  return data;
}

export async function createCategory(slug: string, body: { name: string; is_active: boolean }) {
  const { data } = await api.post<Category>(`${organizationPath(slug)}/categories/`, body);
  return data;
}

export async function updateCategory(slug: string, categoryId: number, changes: { name?: string; is_active?: boolean }) {
  const { data } = await api.patch<Category>(`${organizationPath(slug)}/categories/${categoryId}/`, changes);
  return data;
}

export async function deleteCategory(slug: string, categoryId: number) {
  await api.delete(`${organizationPath(slug)}/categories/${categoryId}/`);
}

/** Active categories, for ticket forms in the customer portal. */
export async function listPublicCategories(slug: string) {
  const { data } = await api.get<CategorySummary[]>(`${portalPath(slug)}/categories/`, { anonymous: true });
  return data;
}
