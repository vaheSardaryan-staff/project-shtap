import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, configureAuth } from "../api/client";
import type { User } from "../api/types";

// sessionStorage: cleared when the tab closes; not a cookie, so no CSRF.
const STORAGE_KEY = "triage.session";

interface Session {
  token: string;
  user: User;
  expiresAt: number;
}

interface AuthState {
  user: User | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
  token: () => string | null;
}

const AuthContext = createContext<AuthState | null>(null);

function loadSession(): Session | null {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const session = JSON.parse(raw) as Session;
    return session.expiresAt > Date.now() ? session : null;
  } catch {
    return null;
  }
}

// Read by the API client synchronously. Child effects (e.g. the live alert stream)
// run before this provider's effects, so the token must not be wired in an effect.
let current: Session | null = null;
let onUnauthorized: () => void = () => undefined;
configureAuth(
  () => (current && current.expiresAt > Date.now() ? current.token : null),
  () => onUnauthorized(),
);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(() => (current = loadSession()));

  const logout = useCallback(() => {
    current = null;
    try {
      sessionStorage.removeItem(STORAGE_KEY);
    } catch {
      /* storage unavailable (private mode): nothing to clear */
    }
    setSession(null);
  }, []);
  onUnauthorized = logout;

  const login = useCallback(async (username: string, password: string) => {
    const res = await api.login(username, password);
    const next = { token: res.access_token, user: res.user, expiresAt: Date.now() + res.expires_in * 1000 };
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      /* still works for this tab without persistence */
    }
    current = next;
    setSession(next);
  }, []);

  const token = useCallback(() => (session && session.expiresAt > Date.now() ? session.token : null), [session]);

  useEffect(() => {
    if (!session) return;
    const id = setTimeout(logout, Math.max(0, session.expiresAt - Date.now()));
    return () => clearTimeout(id);
  }, [session, logout]);

  const value = useMemo(() => ({ user: session?.user ?? null, login, logout, token }), [session, login, logout, token]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
