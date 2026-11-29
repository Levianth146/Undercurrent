import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { App } from "./app/App";
import { shouldRetry } from "./api/client";
import { initWebSentry } from "./sentry";
import { applyTheme } from "./theme/applyTheme";
import { loadPrefs } from "./state/prefs";
import "./theme/fonts.css";
import "./theme/tokens.css";
import "./theme/ag-grid-uc.css";
import "./theme/layout.css";

initWebSentry();

const prefs = loadPrefs();
applyTheme(prefs.theme);
document.documentElement.lang = prefs.lang;

const qc = new QueryClient({
  defaultOptions: {
    queries: { retry: shouldRetry, refetchOnWindowFocus: false },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
);
