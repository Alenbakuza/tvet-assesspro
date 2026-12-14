import { createAuthStore } from "@assess/auth";

/** Phones are personal devices: the session survives an app restart. Tokens are short-lived (spec 9.4). */
export const auth = createAuthStore("local", "assess.auth.student");
