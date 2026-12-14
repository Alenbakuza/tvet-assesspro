/** Shared response shapes. Screen-specific shapes live next to the screens that use them. */
export type Uuid = string;
export type IsoDate = string;
export type IsoDateTime = string;
export type Num = number | string;

export interface Me {
  id: Uuid;
  kind: "staff" | "student";
  roles: string[];
  display_name: string;
  department: string | null;
  subjects: Array<{ id: Uuid; code: string; name: string }>;
  student: { student_no: string; first_name: string; last_name: string; campus: string; programme: string } | null;
  locale: "en-ZA" | "zu-ZA";
  unread_notifications: number;
}

export interface PublicConfig {
  college_name: string;
  timezone: string;
  seb_enforced: boolean;
  dev_sign_in: boolean;
  params: Record<string, number>;
}

export interface Notification {
  id: Uuid;
  template_id: string;
  params: Record<string, unknown>;
  link: string | null;
  priority: string;
  created_at: IsoDateTime;
  read_at: IsoDateTime | null;
}

export interface Subject {
  id: Uuid;
  code: string;
  name: string;
  level: string;
  department: string;
  requires_external_moderation: boolean;
  programme: string | null;
}

export interface StaffRef {
  id: Uuid;
  full_name: string;
  roles: string[];
  department: string | null;
}
