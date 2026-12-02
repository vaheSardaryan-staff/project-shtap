import { Card, Text, Title } from "@mantine/core";
import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import type { Role } from "../api/types";
import { useAuth } from "./AuthContext";

/** UX only: the server enforces permissions. */
export function RequireAuth({ children, roles }: { children: ReactNode; roles?: Role[] }) {
  const { user } = useAuth();
  const location = useLocation();
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (roles && !roles.includes(user.role)) {
    return (
      <Card maw={480} mx="auto" mt="xl" ta="center">
        <Title order={3}>Not available for your role</Title>
        <Text c="dimmed" size="sm">This page needs one of: {roles.join(", ")}.</Text>
      </Card>
    );
  }
  return <>{children}</>;
}
