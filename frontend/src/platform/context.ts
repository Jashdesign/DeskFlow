import { useQuery } from '@tanstack/react-query';
import { useCallback } from 'react';
import { useSearchParams } from 'react-router';

import { listPlans } from '@/api/platform';
import { fetchAllPages } from '@/api/request';
import { platformHref } from '@/config/site';
import { useSite } from '@/config/site-context';

export const platformKeys = {
  all: ['platform'] as const,
  dashboard: ['platform', 'dashboard'] as const,
  organizations: ['platform', 'organizations'] as const,
  organization: (id: number) => ['platform', 'organizations', id] as const,
  members: (id: number) => ['platform', 'organizations', id, 'members'] as const,
  plans: ['platform', 'plans'] as const,
  plan: (id: number) => ['platform', 'plans', id] as const,
  subscriptions: ['platform', 'subscriptions'] as const,
  subscription: (id: number) => ['platform', 'subscriptions', id] as const,
  auditLogs: ['platform', 'audit-logs'] as const,
};

export const NOT_PLATFORM_ADMIN = "This account isn't a DeskFlow platform administrator.";

/** A platform path on this site: /platform/plans locally, /plans on the admin host. */
export function usePlatformPath() {
  const site = useSite();
  return useCallback((to: string) => platformHref(site, to), [site]);
}

/** Every plan, for filters and plan pickers. */
export function useAllPlans() {
  return useQuery({ queryKey: [...platformKeys.plans, 'all'], queryFn: () => fetchAllPages(listPlans) });
}

export function positiveInt(value: string | null) {
  const number = Number(value);
  return value && Number.isInteger(number) && number > 0 ? number : undefined;
}

/** List filters kept in the URL, so other pages can link to a filtered list. */
export function useUrlFilters() {
  const [params, setParams] = useSearchParams();
  const update = useCallback(
    (changes: Record<string, string>) =>
      setParams(
        (current) => {
          const next = new URLSearchParams(current);
          // Any filter change starts again from the first page.
          if (!('page' in changes)) next.delete('page');
          for (const [key, value] of Object.entries(changes)) {
            if (value) next.set(key, value);
            else next.delete(key);
          }
          return next;
        },
        { replace: true },
      ),
    [setParams],
  );
  return [params, update] as const;
}

// Subscription dates are chosen by UTC day, the API's time zone.
export const utcDay = (iso: string) => iso.slice(0, 10);
export const startOfUtcDay = (day: string) => `${day}T00:00:00Z`;
export const endOfUtcDay = (day: string) => `${day}T23:59:59Z`;
