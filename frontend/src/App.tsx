import { type QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';

import { AuthProvider } from '@/auth/AuthProvider';
import { ToastProvider } from '@/components/ui/ToastProvider';
import type { Site } from '@/config/site';
import { SiteContext } from '@/config/site-context';

export function AppProviders({ site, queryClient, children }: { site: Site; queryClient: QueryClient; children: ReactNode }) {
  return (
    <QueryClientProvider client={queryClient}>
      <SiteContext value={site}>
        <ToastProvider>
          <AuthProvider>{children}</AuthProvider>
        </ToastProvider>
      </SiteContext>
    </QueryClientProvider>
  );
}
