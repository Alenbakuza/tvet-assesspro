/**
 * OpenID Connect authorisation code flow with PKCE (spec 8.2: Keycloak for staff and students).
 * Used only when VITE_OIDC_ISSUER is configured; local development uses the dev sign-in picker.
 * No client secret is involved: public clients prove possession with the PKCE verifier.
 */
export interface OidcConfig {
  issuer: string;
  clientId: string;
  redirectUri: string;
  scope?: string;
}

const VERIFIER_KEY = "assess.oidc.verifier";
const STATE_KEY = "assess.oidc.state";

function base64Url(bytes: ArrayBuffer | Uint8Array): string {
  const arr = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  let s = "";
  arr.forEach((b) => (s += String.fromCharCode(b)));
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function randomString(len = 48): string {
  return base64Url(crypto.getRandomValues(new Uint8Array(len)));
}

export async function startOidcLogin(cfg: OidcConfig): Promise<void> {
  const verifier = randomString();
  const state = randomString(24);
  const challenge = base64Url(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier)));
  sessionStorage.setItem(VERIFIER_KEY, verifier);
  sessionStorage.setItem(STATE_KEY, state);
  const url = new URL(`${cfg.issuer.replace(/\/$/, "")}/protocol/openid-connect/auth`);
  url.search = new URLSearchParams({
    client_id: cfg.clientId,
    redirect_uri: cfg.redirectUri,
    response_type: "code",
    scope: cfg.scope ?? "openid profile email",
    code_challenge: challenge,
    code_challenge_method: "S256",
    state,
  }).toString();
  window.location.assign(url.toString());
}

/** Completes the redirect leg; returns the access token or null when this is not a callback. */
export async function completeOidcLogin(cfg: OidcConfig): Promise<string | null> {
  const params = new URLSearchParams(window.location.search);
  const code = params.get("code");
  if (!code) return null;
  if (params.get("state") !== sessionStorage.getItem(STATE_KEY)) throw new Error("Sign-in state did not match. Start again.");
  const verifier = sessionStorage.getItem(VERIFIER_KEY) ?? "";
  sessionStorage.removeItem(VERIFIER_KEY);
  sessionStorage.removeItem(STATE_KEY);
  const res = await fetch(`${cfg.issuer.replace(/\/$/, "")}/protocol/openid-connect/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ grant_type: "authorization_code", code, redirect_uri: cfg.redirectUri, client_id: cfg.clientId, code_verifier: verifier }),
  });
  if (!res.ok) throw new Error("Sign-in failed. Start again.");
  const body = (await res.json()) as { access_token: string };
  window.history.replaceState({}, "", window.location.pathname);
  return body.access_token;
}

export function oidcConfigFromEnv(env: Record<string, string | undefined>): OidcConfig | null {
  if (!env.VITE_OIDC_ISSUER || !env.VITE_OIDC_CLIENT_ID) return null;
  return { issuer: env.VITE_OIDC_ISSUER, clientId: env.VITE_OIDC_CLIENT_ID, redirectUri: window.location.origin + "/auth/callback" };
}
