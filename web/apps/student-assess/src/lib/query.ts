import { isApiError } from "@assess/api-client";
import { QueryClient } from "@tanstack/react-query";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      gcTime: 24 * 3600_000,
      networkMode: "offlineFirst",
      retry: (count, err) => !(isApiError(err) && err.status >= 400 && err.status < 500) && count < 2,
      refetchOnWindowFocus: true,
    },
    mutations: { networkMode: "always", retry: false },
  },
});

/** Query keys follow [resource, scope, params] (spec 9.1). */
export const qk = {
  placement: () => ["placement", "me", {}] as const,
  logbook: (pid: string) => ["logbook", pid, {}] as const,
  period: (id: string) => ["logbook-period", id, {}] as const,
  hours: (pid: string) => ["hours", pid, {}] as const,
  opportunities: (params: Record<string, unknown>) => ["opportunities", "me", params] as const,
  opportunity: (id: string) => ["opportunity", id, {}] as const,
  applications: () => ["applications", "me", {}] as const,
  profile: () => ["wil-profile", "me", {}] as const,
  competencies: (pid: string) => ["competencies", pid, {}] as const,
  notifications: () => ["notifications", "me", {}] as const,
  config: () => ["config", "public", {}] as const,
};
