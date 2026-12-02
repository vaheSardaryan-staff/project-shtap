import { MPCard } from "material-plus-ui";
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
      <MPCard style={{ maxWidth: 480, margin: "32px auto 0", textAlign: "center" }}>
        <h1 style={{ fontSize: 18 }}>Not available for your role</h1>
        <p className="small muted">This page needs one of: {roles.join(", ")}.</p>
      </MPCard>
    );
  }
  return <>{children}</>;
}
