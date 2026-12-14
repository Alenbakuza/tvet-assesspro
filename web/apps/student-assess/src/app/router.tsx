import { DevSignIn, RequireAuth } from "@assess/auth";
import { createBrowserRouter, Navigate } from "react-router";
import { ExamsPage } from "../features/ExamsPage";
import { HomePage } from "../features/HomePage";
import { NotificationsPage } from "../features/NotificationsPage";
import { PracticePage, PracticeRunPage } from "../features/PracticePage";
import { ResultsPage } from "../features/ResultsPage";
import { SupportPage } from "../features/SupportPage";
import { auth } from "../lib/auth";
import { RouteError } from "./RouteError";
import { Shell } from "./Shell";

const signIn = (
  <DevSignIn store={auth} kinds={["student"]} title="Sign in to AssessPro"
    intro="Your exams, results and practice tests in one place."
    panel={{ title: "Exams without the guesswork", text: "See where and when you write, get your results the moment they are released, and practise on the same screens you will use in the lab.", points: ["Exam timetable with venue and seat", "Results with a one-tap appeal", "Practice tests that do not count"] }} />
);

export const router = createBrowserRouter([
  {
    path: "/",
    element: <RequireAuth store={auth} signIn={signIn}><Shell /></RequireAuth>,
    errorElement: <RouteError />,
    children: [
      { index: true, element: <HomePage /> },
      { path: "exams", element: <ExamsPage /> },
      { path: "results", element: <ResultsPage /> },
      { path: "practice", element: <PracticePage /> },
      { path: "practice/:id", element: <PracticeRunPage /> },
      { path: "support", element: <SupportPage /> },
      { path: "notifications", element: <NotificationsPage /> },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);
