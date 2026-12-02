import { Anchor, Card, Text, Title } from "@mantine/core";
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
    <Card maw={480} mx="auto" mt="xl" ta="center">
      <Title order={2}>Page not found</Title>
      <Text c="dimmed" mb="sm">This address does not exist.</Text>
      <Anchor component={Link} to="/">Back to the symptom checker</Anchor>
    </Card>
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
