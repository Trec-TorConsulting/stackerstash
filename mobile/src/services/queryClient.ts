import { QueryClient } from '@tanstack/react-query';

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 1000 * 60 * 3, // 3 minutes
      gcTime: 1000 * 60 * 60 * 24, // keep 24h so persisted cache can hydrate offline
      refetchOnWindowFocus: true,
    },
    mutations: {
      retry: 0,
    },
  },
});
