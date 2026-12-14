import { configureAuth, get, type Me } from "@assess/api-client";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";

interface AuthState {
  token: string | null;
  me: Me | null;
  expired: boolean;
  setSession: (token: string, me: Me) => void;
  signOut: (expired?: boolean) => void;
}

/**
 * Session store. Tokens live in sessionStorage by default (cleared when the tab closes).
 * The student PWA opts into localStorage so offline logbook entries can sync after a restart;
 * its tokens are short-lived and refreshed on next sign-in (spec 9.4).
 */
export function createAuthStore(storage: "session" | "local" = "session", key = "assess.auth") {
  const store = create<AuthState>()(
    persist(
      (set) => ({
        token: null,
        me: null,
        expired: false,
        setSession: (token, me) => set({ token, me, expired: false }),
        signOut: (expired = false) => set({ token: null, me: null, expired }),
      }),
      {
        name: key,
        storage: createJSONStorage(() => (storage === "local" ? localStorage : sessionStorage)),
        partialize: (s) => ({ token: s.token, me: s.me }),
      },
    ),
  );
  configureAuth(
    () => store.getState().token,
    () => {
      if (store.getState().token) store.getState().signOut(true);
    },
  );
  return store;
}

export type AuthStore = ReturnType<typeof createAuthStore>;

/** Exchange a bearer token for the caller's profile and keep both. */
export async function establishSession(store: AuthStore, token: string): Promise<Me> {
  store.setState({ token });
  const me = await get<Me>("/me");
  store.getState().setSession(token, me);
  return me;
}

/** Decode a JWT's payload without verifying (display only; the API verifies every request). */
export function tokenExpiry(token: string): number | null {
  try {
    const payload = JSON.parse(atob(token.split(".")[1]!.replace(/-/g, "+").replace(/_/g, "/"))) as { exp?: number };
    return payload.exp ? payload.exp * 1000 : null;
  } catch {
    return null;
  }
}
