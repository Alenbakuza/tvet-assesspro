import { isApiError } from "@assess/api-client";

export function message(err: unknown): string {
  return isApiError(err) ? err.message : err instanceof Error ? err.message : String(err);
}
