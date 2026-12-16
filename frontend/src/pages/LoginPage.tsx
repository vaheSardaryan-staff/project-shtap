import { MPAlert, MPCard } from "material-plus-ui";
import { IconAlertCircle, IconEye, IconEyeOff, IconLock, IconUser } from "@tabler/icons-react";
import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router";
import { useAuth } from "../auth/AuthContext";
import { Button, TextInput } from "../components/form";
import { Tag } from "../components/ui";
import { usePageMeta } from "../hooks/usePageMeta";

const DEMO_USERS = [
  ["dr.grigoryan", "ED physician", "physician"],
  ["nurse.hakobyan", "Triage nurse", "nurse"],
  ["dr.sargsyan", "Senior on-call", "physician"],
  ["admin", "Administrator · audit log", "admin"],
] as const;

export function LoginPage() {
  usePageMeta("Staff sign in · Shtap");
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/staff";
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (user) return <Navigate to={from} replace />;

  /** A demo account fills the form; the previous attempt's error no longer applies. */
  const pickDemo = (name: string) => {
    setUsername(name);
    setPassword("demo1234");
    setError(null);
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username.trim(), password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-band">
    <div className="grid-login">
      <MPCard render={<section aria-labelledby="login-title" />}>
        <span className="pipeline-icon" style={{ width: 48, height: 48, borderRadius: 12, marginBottom: 16 }}><IconLock size={26} aria-hidden /></span>
        <h1 id="login-title">Staff sign in</h1>
        <p className="small muted" style={{ margin: "4px 0 20px" }}>Alerts, roster and audit log are for clinical staff only. Patients never need to sign in.</p>
        <form onSubmit={submit} className="f-form">
          <TextInput id="username" label="Username" autoComplete="username" autoCapitalize="none" spellCheck={false}
            value={username} onChange={setUsername} required icon={<IconUser size={18} />} />
          <div className="f-password">
            <TextInput id="password" label="Password" type={showPassword ? "text" : "password"} autoComplete="current-password"
              value={password} onChange={setPassword} required icon={<IconLock size={18} />} />
            <button type="button" className="f-reveal" aria-pressed={showPassword} aria-controls="password"
              aria-label={showPassword ? "Hide password" : "Show password"} onClick={() => setShowPassword((v) => !v)}>
              {showPassword ? <IconEyeOff size={18} aria-hidden /> : <IconEye size={18} aria-hidden />}
            </button>
          </div>
          <Button type="submit" block loading={busy}>Sign in</Button>
          {error && <MPAlert color="error" variant="tonal" icon={<IconAlertCircle size={18} />} role="alert">{error}</MPAlert>}
        </form>
      </MPCard>
      <MPCard variant="filled">
        <h2 style={{ fontSize: 16 }}>Demo accounts</h2>
        <p className="small muted" style={{ margin: "4px 0 16px" }}>Demo accounts for this public demo. Password <code>demo1234</code>. Click one to fill the form.</p>
        <div className="stack">
          {DEMO_USERS.map(([u, role, kind]) => (
            <div key={u} className="row between">
              <button type="button" className="link-btn" onClick={() => pickDemo(u)}>{u}</button>
              <Tag tone={kind === "admin" ? "purple" : kind === "nurse" ? "green" : "blue"}>{role}</Tag>
            </div>
          ))}
        </div>
      </MPCard>
    </div>
    </div>
  );
}
