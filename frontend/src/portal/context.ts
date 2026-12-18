import { createContext, useContext } from 'react';

import type { OrganizationSummary, TicketStatus } from '@/api/types';

/**
 * What the visitor is to this organization. Only decides what the portal
 * offers; the API checks every request itself.
 */
export type PortalAccess = 'checking' | 'signed-out' | 'customer' | 'staff' | 'none';

export interface PortalContextValue {
  slug: string;
  organization: OrganizationSummary;
  access: PortalAccess;
  /** A path inside this portal: /portal/<slug>/tickets locally, /tickets on the portal's own host. */
  path: (to: string) => string;
}

export const PortalContext = createContext<PortalContextValue | null>(null);

export function usePortal() {
  const portal = useContext(PortalContext);
  if (!portal) throw new Error('usePortal must be used inside the customer portal.');
  return portal;
}

export const portalKeys = {
  organization: (slug: string) => ['portal', slug, 'organization'] as const,
  categories: (slug: string) => ['portal', slug, 'categories'] as const,
  tickets: (slug: string) => ['portal', slug, 'tickets'] as const,
  ticketList: (slug: string, filters: { status?: TicketStatus; page?: number }) =>
    ['portal', slug, 'tickets', 'list', filters] as const,
  ticket: (slug: string, ticketNumber: number) => ['portal', slug, 'tickets', 'detail', ticketNumber] as const,
};
