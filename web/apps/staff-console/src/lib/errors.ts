import { isApiError } from "@assess/api-client";

/** The message to show for a failed request: the problem+json detail, written for people. */
export function message(err: unknown): string {
  return isApiError(err) ? err.message : err instanceof Error ? err.message : String(err);
}

/** Field-level messages from a 422 response, keyed by field name. */
export function fieldErrors(err: unknown): Record<string, string> {
  return isApiError(err) ? err.fieldErrors() : {};
}

/** Every field problem as a list, for summaries above long forms. */
export function problems(err: unknown): string[] {
  return isApiError(err) ? (err.problem.errors ?? []).map((e) => e.message) : [];
}
