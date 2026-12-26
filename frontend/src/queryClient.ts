import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query';

import { ApiError } from '@/api/errors';

export function createQueryClient() {
  // A 403 can mean the user's membership just changed (deactivated, or a new
  // role), so reload it: the layouts then leave the workspace or update the menu.
  const refreshMembershipOn403 = (error: Error, queryKey?: readonly unknown[]) => {
    if (error instanceof ApiError && error.status === 403 && queryKey?.[0] !== 'membership') {
      void queryClient.invalidateQueries({ queryKey: ['membership'] });
    }
  };
  const queryClient = new QueryClient({
    queryCache: new QueryCache({ onError: (error, query) => refreshMembershipOn403(error, query.queryKey) }),
    mutationCache: new MutationCache({ onError: (error) => refreshMembershipOn403(error) }),
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        // Client errors (4xx) won't change on retry; network and server errors might.
        retry: (failureCount, error) =>
          failureCount < 2 && !(error instanceof ApiError && error.status !== null && error.status < 500),
      },
      mutations: { retry: false },
    },
  });
  return queryClient;
}
