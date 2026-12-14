import type { ComponentType } from "react";
import { createBrowserRouter, type RouteObject } from "react-router";
import { Layout } from "./Layout";
import { RouteError } from "./RouteError";
import { TodayPage } from "../features/home/TodayPage";

const lazy = (load: () => Promise<Record<string, unknown>>, name: string): RouteObject["lazy"] =>
  () => load().then((m) => ({ Component: m[name] as ComponentType }));

/** Staff console screens (spec 9.7: A authoring, I invigilation, M marking, R results, S support, N insight, X admin). */
export const router = createBrowserRouter([
  {
    element: <Layout />,
    errorElement: <RouteError />,
    children: [
      { index: true, element: <TodayPage /> },
      { path: "items", lazy: lazy(() => import("../features/items/ItemsPage"), "ItemsPage") }, // A-01
      { path: "items/new", lazy: lazy(() => import("../features/items/ItemEditorPage"), "ItemEditorPage") }, // A-02
      { path: "items/:id", lazy: lazy(() => import("../features/items/ItemDetailPage"), "ItemDetailPage") }, // A-03, A-04
      { path: "items/:id/edit", lazy: lazy(() => import("../features/items/ItemEditorPage"), "ItemEditorPage") }, // A-02
      { path: "assessments", lazy: lazy(() => import("../features/assessments/AssessmentsPage"), "AssessmentsPage") }, // A-07
      { path: "assessments/:id", lazy: lazy(() => import("../features/assessments/AssessmentPage"), "AssessmentPage") }, // A-08
      { path: "papers/:id", lazy: lazy(() => import("../features/assessments/PaperPage"), "PaperPage") }, // A-09, A-10
      { path: "moderation", lazy: lazy(() => import("../features/moderation/ModerationPage"), "ModerationPage") }, // A-11
      { path: "moderation/:id", lazy: lazy(() => import("../features/moderation/ReviewPage"), "ReviewPage") }, // A-12, M-08
      { path: "sessions", lazy: lazy(() => import("../features/sessions/SessionsPage"), "SessionsPage") }, // A-13
      { path: "sessions/:id", lazy: lazy(() => import("../features/sessions/SessionPage"), "SessionPage") }, // A-14, A-15
      { path: "invigilate", lazy: lazy(() => import("../features/invigilate/InvigilatePage"), "InvigilatePage") }, // I-01
      { path: "invigilate/:id", lazy: lazy(() => import("../features/invigilate/MonitorPage"), "MonitorPage") }, // I-02..I-06
      { path: "marking", lazy: lazy(() => import("../features/marking/MarkingPage"), "MarkingPage") }, // M-01
      { path: "marking/:id", lazy: lazy(() => import("../features/marking/WorkbenchPage"), "WorkbenchPage") }, // M-02, M-03
      { path: "batches", lazy: lazy(() => import("../features/batches/BatchesPage"), "BatchesPage") }, // M-04
      { path: "batches/:id", lazy: lazy(() => import("../features/batches/BatchPage"), "BatchPage") }, // M-05..M-07
      { path: "results", lazy: lazy(() => import("../features/results/ResultsPage"), "ResultsPage") }, // R-01
      { path: "results/:id", lazy: lazy(() => import("../features/results/AssessmentResultsPage"), "AssessmentResultsPage") }, // R-02..R-05
      { path: "appeals", lazy: lazy(() => import("../features/appeals/AppealsPage"), "AppealsPage") }, // R-06
      { path: "appeals/:id", lazy: lazy(() => import("../features/appeals/AppealPage"), "AppealPage") }, // R-07
      { path: "accommodations", lazy: lazy(() => import("../features/accommodations/AccommodationsPage"), "AccommodationsPage") }, // S-01, S-02
      { path: "integrity", lazy: lazy(() => import("../features/integrity/IntegrityPage"), "IntegrityPage") }, // S-05, S-07
      { path: "integrity/:id", lazy: lazy(() => import("../features/integrity/CasePage"), "CasePage") }, // S-06
      { path: "analytics", lazy: lazy(() => import("../features/analytics/AnalyticsPage"), "AnalyticsPage") }, // N-01
      { path: "analytics/:id", lazy: lazy(() => import("../features/analytics/AssessmentAnalyticsPage"), "AssessmentAnalyticsPage") }, // N-02
      { path: "admin/venues", lazy: lazy(() => import("../features/admin/VenuesPage"), "VenuesPage") }, // X-01
      { path: "admin/calendar", lazy: lazy(() => import("../features/admin/CalendarPage"), "CalendarPage") }, // X-02
      { path: "admin/grading", lazy: lazy(() => import("../features/admin/GradingPage"), "GradingPage") }, // X-03
      { path: "admin/staff", lazy: lazy(() => import("../features/admin/StaffPage"), "StaffPage") }, // X-04
      { path: "admin/settings", lazy: lazy(() => import("../features/admin/SettingsPage"), "SettingsPage") }, // X-05
      { path: "admin/audit", lazy: lazy(() => import("../features/admin/AuditPage"), "AuditPage") }, // X-06
    ],
  },
]);
