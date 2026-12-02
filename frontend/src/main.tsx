import "@fontsource-variable/inter";
import "@fontsource-variable/noto-serif";
import "@fontsource-variable/noto-serif-armenian";
import "@fontsource-variable/noto-sans-armenian";
import "./app.css";
import "./brand.css";

import { MPSnackbarProvider, MPTooltipProvider } from "material-plus-ui";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { App } from "./App";
import { AuthProvider } from "./auth/AuthContext";
import { applyStoredScheme } from "./theme/scheme";

applyStoredScheme();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MPTooltipProvider>
      <MPSnackbarProvider position="bottom-end" limit={4}>
        <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
          <AuthProvider>
            <App />
          </AuthProvider>
        </BrowserRouter>
      </MPSnackbarProvider>
    </MPTooltipProvider>
  </StrictMode>,
);
