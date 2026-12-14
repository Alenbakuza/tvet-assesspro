import "@fontsource-variable/inter";
import "@fontsource/fira-code/latin-500.css";
import { setupI18n } from "@assess/i18n";
import { ToastProvider } from "@assess/ui";
import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router";
import { router } from "./app/router";
import { queryClient } from "./lib/query";
import "./index.css";

setupI18n();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
    </QueryClientProvider>
  </StrictMode>,
);
