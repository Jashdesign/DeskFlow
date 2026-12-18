import { createContext, useContext } from 'react';

import type { CurrentMembership } from '@/api/types';

export interface StaffContextValue {
  slug: string;
  membership: CurrentMembership;
  isAdmin: boolean;
  /** A staff-app path on this site: /app/tickets locally, /tickets on the staff host. */
  path: (to: string) => string;
}

export const StaffContext = createContext<StaffContextValue | null>(null);

export function useStaff() {
  const staff = useContext(StaffContext);
  if (!staff) throw new Error('useStaff must be used inside the staff app.');
  return staff;
}

export const membershipKey = (slug: string) => ['membership', slug] as const;
