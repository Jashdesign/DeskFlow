import { QueryClient } from '@tanstack/react-query';

import { ApiError } from '@/api/errors';

export function createQueryClient() {
  return new QueryClient({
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
}
