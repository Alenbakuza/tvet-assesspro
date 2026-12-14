import { createBrowserRouter, Navigate } from "react-router";
import { ExamPage } from "../features/ExamPage";
import { ReadinessPage } from "../features/ReadinessPage";
import { StartPage } from "../features/StartPage";
import { RouteError } from "./RouteError";

export const router = createBrowserRouter([
  { path: "/", element: <StartPage />, errorElement: <RouteError /> },
  { path: "/exam", element: <ExamPage />, errorElement: <RouteError /> },
  { path: "/check", element: <ReadinessPage />, errorElement: <RouteError /> },
  { path: "*", element: <Navigate to="/" replace /> },
]);
