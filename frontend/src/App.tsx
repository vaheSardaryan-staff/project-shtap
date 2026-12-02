import { MPCard } from "material-plus-ui";
import { Link, Route, Routes } from "react-router-dom";
import { RequireAuth } from "./auth/RequireAuth";
import { Layout } from "./components/Layout";
import { AuditPage } from "./pages/AuditPage";
import { KnowledgePage } from "./pages/KnowledgePage";
import { LoginPage } from "./pages/LoginPage";
import { StaffDashboardPage } from "./pages/StaffDashboardPage";
import { SymptomCheckerPage } from "./pages/SymptomCheckerPage";

function NotFound() {
  return (
    <MPCard style={{ maxWidth: 480, margin: "32px auto 0", textAlign: "center" }}>
      <h1>Page not found</h1>
      <p className="muted" style={{ margin: "8px 0 12px" }}>This address does not exist.</p>
      <Link to="/">Back to the symptom checker</Link>
    </MPCard>
  );
}

export function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<SymptomCheckerPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/staff" element={<RequireAuth><StaffDashboardPage /></RequireAuth>} />
        <Route path="/knowledge" element={<KnowledgePage />} />
        <Route path="/audit" element={<RequireAuth roles={["admin"]}><AuditPage /></RequireAuth>} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Layout>
  );
}
