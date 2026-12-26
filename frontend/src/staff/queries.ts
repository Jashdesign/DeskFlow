import { useQuery } from '@tanstack/react-query';

import { listMembers } from '@/api/organizations';
import { fetchAllPages } from '@/api/request';
import { type StaffTicketFilters, listCategories } from '@/api/tickets';

export const staffKeys = {
  all: (slug: string) => ['staff', slug] as const,
  tickets: (slug: string) => ['staff', slug, 'tickets'] as const,
  ticketLists: (slug: string) => ['staff', slug, 'tickets', 'list'] as const,
  ticketList: (slug: string, filters: StaffTicketFilters) => ['staff', slug, 'tickets', 'list', filters] as const,
  ticket: (slug: string, ticketNumber: number) => ['staff', slug, 'tickets', 'detail', ticketNumber] as const,
  history: (slug: string, ticketNumber: number) => ['staff', slug, 'tickets', 'history', ticketNumber] as const,
  assignees: (slug: string) => ['staff', slug, 'assignees'] as const,
  members: (slug: string) => ['staff', slug, 'members'] as const,
  invitations: (slug: string) => ['staff', slug, 'invitations'] as const,
  categories: (slug: string) => ['staff', slug, 'categories'] as const,
  automation: (slug: string) => ['staff', slug, 'automation'] as const,
  plan: (slug: string) => ['staff', slug, 'plan'] as const,
};

const REFERENCE_STALE_MS = 5 * 60_000;

/** Active Company Admins and Support Agents, for assignee choices. */
export function useAssignees(slug: string) {
  return useQuery({
    queryKey: staffKeys.assignees(slug),
    queryFn: () => fetchAllPages((page) => listMembers(slug, { is_active: true, page })),
    staleTime: REFERENCE_STALE_MS,
  });
}

/** Every category of the organization, active or not. */
export function useAllCategories(slug: string) {
  return useQuery({
    queryKey: [...staffKeys.categories(slug), 'all'],
    queryFn: () => fetchAllPages((page) => listCategories(slug, page)),
    staleTime: REFERENCE_STALE_MS,
  });
}
