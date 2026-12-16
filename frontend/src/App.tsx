import { MPCard } from "material-plus-ui";
import { Link, Route, Routes, useLocation } from "react-router";
import type { Lang } from "./api/types";
import { RequireAuth } from "./auth/RequireAuth";
import { useAuth } from "./auth/AuthContext";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Layout } from "./components/Layout";
import { usePageMeta } from "./hooks/usePageMeta";
import { LANDING } from "./i18n/landing";
import { browserLang } from "./i18n/patient";
import { AuditPage } from "./pages/AuditPage";
import { KnowledgePage } from "./pages/KnowledgePage";
import { LoginPage } from "./pages/LoginPage";
import { StaffDashboardPage } from "./pages/StaffDashboardPage";
import { SymptomCheckerPage } from "./pages/SymptomCheckerPage";

function NotFound({ lang }: { lang: Lang }) {
  usePageMeta(`${LANDING.notFound[lang]} · Shtap`, lang);
  return (
    <MPCard className="message-card">
      <h1>{LANDING.notFound[lang]}</h1>
      <p className="muted" style={{ margin: "8px 0 12px" }}>{LANDING.notFoundText[lang]}</p>
      <Link to="/">{LANDING.notFoundBack[lang]}</Link>
    </MPCard>
  );
}

export function App() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  // Visitors get the browser's language; signed-in staff stay in English.
  const lang: Lang = user ? "en" : browserLang();
  // Two boundaries: a crashed page keeps the header (and is cleared by navigating); a crashed header still
  // leaves the explanation and the emergency numbers on screen.
  return (
    <ErrorBoundary lang={lang}>
      <Layout>
        <ErrorBoundary lang={lang} resetKey={pathname}>
          <Routes>
            <Route path="/" element={<SymptomCheckerPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/staff" element={<RequireAuth><StaffDashboardPage /></RequireAuth>} />
            <Route path="/knowledge" element={<KnowledgePage />} />
            <Route path="/audit" element={<RequireAuth roles={["admin"]}><AuditPage /></RequireAuth>} />
            <Route path="*" element={<NotFound lang={lang} />} />
          </Routes>
        </ErrorBoundary>
      </Layout>
    </ErrorBoundary>
  );
}
