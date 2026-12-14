/**
 * Typed client for the AssessPro API (spec 9.1: openapi-typescript + openapi-fetch).
 * `schema.d.ts` is generated from the backend's OpenAPI document with `pnpm gen:api`.
 *
 * Every non-2xx response is turned into an ApiError carrying the RFC 9457 problem+json body,
 * so screens can show `detail` and map `errors[]` onto form fields.
 */
import createClient, { type Middleware } from "openapi-fetch";
import type { paths } from "./schema";

export type { paths } from "./schema";

export const API_PREFIX = "/api/v1/assess";

export interface FieldProblem {
  field: string;
  code: string;
  message: string;
}

export interface Problem {
  type?: string;
  title: string;
  status: number;
  detail?: string;
  code: string;
  errors?: FieldProblem[];
  request_id?: string;
  [extra: string]: unknown;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly problem: Problem;

  constructor(problem: Problem) {
    super(problem.detail ?? problem.title);
    this.name = "ApiError";
    this.status = problem.status;
    this.code = problem.code;
    this.problem = problem;
  }

  /** Field-level messages keyed by the last segment of the field path (body.contact.email -> email). */
  fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {};
    for (const e of this.problem.errors ?? []) {
      const key = e.field.split(".").slice(-1)[0] ?? e.field;
      out[key] ??= e.message;
    }
    return out;
  }
}

export function isApiError(e: unknown, code?: string): e is ApiError {
  return e instanceof ApiError && (code === undefined || e.code === code);
}

type TokenGetter = () => string | null;
type UnauthorisedHandler = () => void;

let getToken: TokenGetter = () => null;
let onUnauthorised: UnauthorisedHandler = () => {};

/** Called once by @assess/auth so every request carries the signed-in user's bearer token. */
export function configureAuth(tokenGetter: TokenGetter, unauthorised: UnauthorisedHandler): void {
  getToken = tokenGetter;
  onUnauthorised = unauthorised;
}

const authMiddleware: Middleware = {
  onRequest({ request }) {
    const token = getToken();
    if (token) request.headers.set("Authorization", `Bearer ${token}`);
    if (!request.headers.has("Accept-Language")) {
      request.headers.set("Accept-Language", document.documentElement.lang || "en-ZA");
    }
    return request;
  },
  async onResponse({ response }) {
    if (response.ok) return response;
    let problem: Problem;
    try {
      problem = (await response.clone().json()) as Problem;
    } catch {
      problem = { title: response.statusText || "Request failed", status: response.status, code: "HTTP_" + response.status };
    }
    problem.status ??= response.status;
    problem.code ??= "HTTP_" + response.status;
    if (response.status === 401) onUnauthorised();
    throw new ApiError(problem);
  },
  onError({ error }) {
    // Network failures (offline, server down) surface as a problem too so screens have one error path.
    if (error instanceof ApiError) return error;
    return new ApiError({
      title: "We could not reach the server",
      detail: "Check your connection and try again.",
      status: 0,
      code: "NETWORK",
    });
  },
};

export const api = createClient<paths>({ baseUrl: API_PREFIX });
api.use(authMiddleware);

/**
 * Untyped JSON helper for endpoints whose responses are free-form objects in the OpenAPI document.
 * Goes through the same middleware (auth, problem+json) as the typed client.
 */
export async function request<T = unknown>(
  method: "GET" | "POST" | "PUT" | "DELETE",
  path: string,
  options: { body?: unknown; query?: Record<string, string | number | boolean | undefined | null>; idempotencyKey?: string; ifMatch?: string | number; form?: FormData } = {},
): Promise<T> {
  const url = new URL(API_PREFIX + path, window.location.origin);
  for (const [k, v] of Object.entries(options.query ?? {})) {
    if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, String(v));
  }
  const headers = new Headers({ Accept: "application/json, application/problem+json" });
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  headers.set("Accept-Language", document.documentElement.lang || "en-ZA");
  if (options.idempotencyKey) headers.set("Idempotency-Key", options.idempotencyKey);
  if (options.ifMatch !== undefined) headers.set("If-Match", `"${options.ifMatch}"`);
  let body: BodyInit | undefined;
  if (options.form) body = options.form;
  else if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(options.body);
  }
  let response: Response;
  try {
    response = await fetch(url, { method, headers, body });
  } catch {
    throw new ApiError({ title: "We could not reach the server", detail: "Check your connection and try again.", status: 0, code: "NETWORK" });
  }
  if (!response.ok) {
    let problem: Problem;
    try {
      problem = (await response.json()) as Problem;
    } catch {
      problem = { title: response.statusText || "Request failed", status: response.status, code: "HTTP_" + response.status };
    }
    problem.status ??= response.status;
    problem.code ??= "HTTP_" + response.status;
    if (response.status === 401) onUnauthorised();
    throw new ApiError(problem);
  }
  const etag = response.headers.get("ETag");
  if (response.status === 204) return undefined as T;
  const type = response.headers.get("Content-Type") ?? "";
  if (!type.includes("json")) return (await response.blob()) as T;
  const data = (await response.json()) as T;
  if (etag && data && typeof data === "object") Object.defineProperty(data, "__etag", { value: etag.replace(/"/g, ""), enumerable: false });
  return data;
}

/** The ETag the API returned with a record, for optimistic concurrency (If-Match). */
export function etagOf(record: unknown): string | undefined {
  return record && typeof record === "object" ? (record as { __etag?: string }).__etag : undefined;
}

export const get = <T>(path: string, query?: Record<string, string | number | boolean | undefined | null>) => request<T>("GET", path, { query });
export const post = <T>(path: string, body?: unknown, opts: { idempotencyKey?: string; ifMatch?: string | number } = {}) =>
  request<T>("POST", path, { body, ...opts });
export const put = <T>(path: string, body?: unknown, opts: { idempotencyKey?: string; ifMatch?: string | number } = {}) =>
  request<T>("PUT", path, { body, ...opts });
export const del = <T>(path: string) => request<T>("DELETE", path);

/** Upload a file; the server scans it before returning, so a resolved promise means the file is usable. */
export async function upload(file: File, purpose: "evidence" | "document" = "document"): Promise<{ file_id: string; sha256: string; size_bytes: number }> {
  const form = new FormData();
  form.set("file", file);
  form.set("purpose", purpose);
  return request("POST", "/uploads", { form });
}

/** Downloads a file via a short-lived signed link (the API checks access to the owning record). */
export async function openFile(fileId: string): Promise<void> {
  const { url } = await post<{ url: string }>(`/files/${fileId}/link`);
  // The link answers with Content-Disposition: attachment, so this downloads without leaving the page
  // (and is not caught by pop-up blockers the way window.open after an await is).
  window.location.assign(url);
}

/** Downloads a binary endpoint (PDF, CSV, ZIP) with the bearer token and saves it. */
export async function download(path: string, filename: string): Promise<void> {
  const blob = await request<Blob>("GET", path);
  const href = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(href), 10_000);
}

export * from "./types";
