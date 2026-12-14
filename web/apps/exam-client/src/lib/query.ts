import { isApiError } from "@assess/api-client";
import { QueryClient } from "@tanstack/react-query";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 15_000, retry: (count, err) => !(isApiError(err) && err.status >= 400 && err.status < 500) && count < 2 },
    mutations: { retry: false },
  },
});
