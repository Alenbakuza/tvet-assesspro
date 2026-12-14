export interface MyExam {
  id: string; starts_at: string; duration_min: number; status: string; extension_min: number; assessment_name: string; total_marks: string;
  subject_code: string; subject_name: string; venue_name: string; campus: string; seat_no: number | null; candidate_code: string;
  candidate_status: string; extra_minutes: number; attempt_status: string | null; submitted_at: string | null; receipt_ref: string | null;
  accommodations: Array<{ label: string }>; total_minutes: number;
}
export interface MyResult {
  id: string; raw_marks: string; percentage: string; symbol: string | null; status: string; released_at: string;
  components: { capped?: boolean; sections?: Record<string, string>; adjustment?: string } | null;
  assessment_id: string; assessment_name: string; kind: string; weight_pct: string; total_marks: string; pass_mark_pct: string;
  subject_code: string; subject_name: string; period_name: string; appeal: { id: string; reference: string; status: string } | null;
  appeal_until: string | null; can_appeal: boolean; passed: boolean;
}
export interface MyAppeal {
  id: string; reference: string; kind: string; status: string; outcome: string | null; reason: string; submitted_at: string; decided_at: string | null;
  decision_note: string | null; previous_marks: string | null; remark_marks: string | null; final_marks: string | null; result_id: string;
  raw_marks: string; percentage: string; assessment_name: string; total_marks: string; subject_code: string; subject_name: string;
  history: Array<{ event: string; at: string }>;
}
export interface MyAccommodation {
  id: string; kind: string; value: Record<string, unknown>; valid_from: string; valid_to: string | null; status: string; source: string;
  notes: string | null; decision_reason: string | null; decided_at: string | null; created_at: string;
}
export interface PracticeTest { id: string; name: string; duration_min: number; items: number; subject_code: string; subject_name: string; best_pct: number | null; tries: number }
export interface Notice { id: string; template_id: string; priority: string; link: string | null; created_at: string; read_at: string | null; text: string }

export const KINDS: Record<string, string> = {
  extra_time: "Extra time", rest_breaks: "Rest breaks", reader: "Reader", scribe: "Scribe", large_font: "Large font",
  high_contrast: "High contrast", screen_reader: "Screen reader", separate_venue: "Separate venue", other: "Other",
};
