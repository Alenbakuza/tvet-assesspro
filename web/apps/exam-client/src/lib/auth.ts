import { configureAuth } from "@assess/api-client";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";

export interface Accommodation { label: string; font_scale?: number | null; extra_time_pct?: number | null; high_contrast?: boolean; screen_reader?: boolean; support_person?: boolean; rest_break_min?: number | null }

export interface Admission {
  exam_token: string;
  attempt_id: string;
  session_id: string;
  candidate: { name: string; student_no: string; code: string; seat_no: string | null };
  assessment: { name: string; subject_code: string; subject_name: string; venue: string };
  accommodations: Accommodation[];
  status: string;
  session_status: string;
}

interface ExamAuth {
  admission: Admission | null;
  set: (a: Admission) => void;
  clear: () => void;
}

/**
 * The candidate's admission lives in sessionStorage: a browser restart on the lab machine needs the
 * token again from the invigilator, but a page reload resumes the attempt where it was.
 */
export const examAuth = create<ExamAuth>()(
  persist((set) => ({ admission: null, set: (admission) => set({ admission }), clear: () => set({ admission: null }) }), {
    name: "assess.exam.admission",
    storage: createJSONStorage(() => sessionStorage),
  }),
);

configureAuth(() => examAuth.getState().admission?.exam_token ?? null, () => {
  /* 401 is handled on the exam screen: the attempt view shows "ask the invigilator for a new token". */
});

/** A stable id per browser profile, sent with the token exchange so the invigilator sees re-admissions. */
export function clientId(): string {
  const k = "assess.exam.client_id";
  try {
    let v = localStorage.getItem(k);
    if (!v) { v = crypto.randomUUID(); localStorage.setItem(k, v); }
    return v;
  } catch {
    return "ephemeral-" + Math.random().toString(36).slice(2);
  }
}
