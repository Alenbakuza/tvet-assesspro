import { get } from "@assess/api-client";
import { useQuery } from "@tanstack/react-query";

export interface SubjectRef { id: string; code: string; name: string; level: string; department: string; requires_external_moderation: boolean; programme: string }
export interface PeriodRef { id: string; name: string; starts_on: string; ends_on: string; current: boolean }
export interface StaffRow { id: string; full_name: string; staff_no: string; roles: string[]; department: string | null; access_expires_at: string | null }
export interface VenueRef { id: string; name: string; kind: string; capacity: number; accessible: boolean; campus: string }

const day = 24 * 3600_000;

/** Reference data changes rarely, so it is cached for the whole visit. */
export const useSubjects = () => useQuery({ queryKey: ["ref", "subjects"], queryFn: () => get<SubjectRef[]>("/reference/subjects"), staleTime: day });
export const usePeriods = () => useQuery({ queryKey: ["ref", "periods"], queryFn: () => get<PeriodRef[]>("/reference/periods"), staleTime: day });
export const useVenues = () => useQuery({ queryKey: ["ref", "venues"], queryFn: () => get<VenueRef[]>("/reference/venues"), staleTime: day });
export const useStaff = (role?: string, subjectId?: string) =>
  useQuery({ queryKey: ["ref", "staff", role, subjectId], queryFn: () => get<StaffRow[]>("/reference/staff", { role, subject_id: subjectId }), staleTime: 600_000 });
