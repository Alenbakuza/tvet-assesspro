import { createAuthStore } from "@assess/auth";

/** Staff sessions live in sessionStorage: closing the tab on a shared machine signs out. */
export const auth = createAuthStore("session", "assess.auth.console");

export function hasRole(me: { roles: string[] } | null | undefined, ...want: string[]): boolean {
  return !!me?.roles.some((r) => want.includes(r));
}

export const ROLE = {
  author: ["lecturer", "moderator", "hod"],
  moderate: ["moderator", "external_moderator", "hod"],
  exams: ["exam_officer", "hod", "administrator"],
  invigilate: ["invigilator", "exam_officer"],
  mark: ["marker", "lecturer", "moderator", "hod"],
  batches: ["hod", "exam_officer"],
  results: ["hod", "exam_officer"],
  appeals: ["hod", "exam_officer"],
  access: ["accessibility_officer", "exam_officer"],
  integrity: ["integrity_officer", "exam_officer", "hod"],
  analytics: ["analyst", "hod", "exam_officer", "information_officer", "administrator"],
  admin: ["administrator"],
  audit: ["administrator", "information_officer"],
} as const;
