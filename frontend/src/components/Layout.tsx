import {
  IconBook2, IconChevronDown, IconHeartbeat, IconLayoutDashboard, IconLogout, IconMenu2, IconMoon, IconShieldCheck, IconSun,
} from "@tabler/icons-react";
import { MPDrawer, MPHeader, MPIconButton, MPMenu, MPMenuItem } from "material-plus-ui";
import { startTransition, useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { useScheme } from "../theme/scheme";
import { browserLang } from "../i18n/patient";
import { EmergencyBar } from "./Landing";
import { TrackButton, TrackProvider } from "./TrackRequest";

function ServerStatus() {
  const [state, setState] = useState<"checking" | "ok" | "down">("checking");
  useEffect(() => {
    let alive = true;
    const check = () => api.health().then(
      (h) => alive && setState(h.status === "ok" ? "ok" : "down"),
      () => alive && setState("down"),
    );
    void check();
    const id = setInterval(check, 30_000);
    return () => { alive = false; clearInterval(id); };
  }, []);
  const tone = { checking: "wait", ok: "ok", down: "down" }[state];
  const label = { checking: "Connecting…", ok: "Online", down: "Server unreachable" }[state];
  return <span className="status-pill hide-xs" data-tone={tone} role="status"><span className="dot" aria-hidden />{label}</span>;
}

function ThemeToggle() {
  const [scheme, toggle] = useScheme();
  return (
    <button type="button" className="footer-link" onClick={toggle}>
      {scheme === "dark" ? <IconSun size={14} aria-hidden /> : <IconMoon size={14} aria-hidden />}
      {scheme === "dark" ? "Light mode" : "Dark mode"}
    </button>
  );
}

/** Visitors only need the symptom checker, so navigation exists for signed-in staff only. */
const STAFF_LINKS = [
  { to: "/staff", label: "Staff dashboard", icon: IconLayoutDashboard },
  { to: "/", label: "Symptom checker", icon: IconHeartbeat },
  { to: "/knowledge", label: "Knowledge base", icon: IconBook2 },
];

function NavLinks({ links }: { links: typeof STAFF_LINKS }) {
  return (
    <>
      {links.map((l) => (
        <NavLink key={l.to} to={l.to} end={l.to === "/"} className="nav-link">
          <l.icon size={18} aria-hidden />{l.label}
        </NavLink>
      ))}
    </>
  );
}

export function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const links = [...STAFF_LINKS, ...(user?.role === "admin" ? [{ to: "/audit", label: "Audit log", icon: IconShieldCheck }] : [])];

  useEffect(() => setMenuOpen(false), [location.pathname]);

  return (
    <TrackProvider>
      <a href="#main" className="skip-link">Skip to main content</a>
      {/* Public pages open with what to do in an emergency; staff work on the dashboard without it. */}
      {!user && <EmergencyBar lang={browserLang()} />}
      <MPHeader className="app-header" position="sticky" variant="outlined" maxWidth="1360px"
        brand={
          <div className="row nowrap" style={{ ["--gap" as string]: "12px" }}>
            {user && (
              <span className="mobile-only">
                <MPIconButton variant="text" label="Open menu" icon={<IconMenu2 size={22} />} onClick={() => setMenuOpen(true)} />
              </span>
            )}
            <Link to="/" className="brand" aria-label="Shtap home">
              <img src="/logo.svg" alt="" width={36} height={36} style={{ display: "block", flex: "none" }} />
              <span className="brand-name">Shtap</span>
            </Link>
            {user && (
              <nav aria-label="Main" className="row nowrap desktop-only" style={{ ["--gap" as string]: "4px", marginLeft: 12 }}>
                <NavLinks links={links} />
              </nav>
            )}
          </div>
        }
        actions={
          <div className="row nowrap" style={{ ["--gap" as string]: "8px" }}>
            {/* For patients: staff follow requests on the dashboard, and their header has no room on a phone. */}
            {!user && <TrackButton />}
            {user && <ServerStatus />}
            {user ? (
              <MPMenu align="end" trigger={
                <button type="button" className="account-btn" aria-label="Account menu">
                  <span className="avatar-initials" data-on="true" aria-hidden>{initials(user.display_name)}</span>
                  <span className="hide-xs" style={{ textAlign: "left" }}>
                    <span className="small semibold s-truncate" style={{ display: "block", maxWidth: 180 }}>{user.display_name}</span>
                    <span className="xs muted" style={{ display: "block", textTransform: "capitalize" }}>{user.role}</span>
                  </span>
                  <IconChevronDown size={14} aria-hidden />
                </button>
              }>
                {/* One transition, so logging out and leaving /staff commit together. Separately, the logout
                    renders first and the auth guard sends the user to /login instead of the public page. */}
                <MPMenuItem description={`Signed in as ${user.username}`} startIcon={<IconLogout size={16} />} color="error"
                  onClick={() => startTransition(() => { logout(); navigate("/"); })}>
                  Sign out
                </MPMenuItem>
              </MPMenu>
            ) : (
              location.pathname !== "/login" && <Link to="/login" className="pill-link">Staff sign in</Link>
            )}
          </div>
        } />

      {user && (
        <MPDrawer side="left" open={menuOpen} onOpenChange={setMenuOpen} title="Shtap" extent={280}>
          <nav aria-label="Mobile" className="mobile-nav">
            <NavLinks links={links} />
          </nav>
        </MPDrawer>
      )}

      <main id="main" className="page">{children}</main>
      <footer className="footer-note">
        <div className="row" style={{ justifyContent: "center", ["--gap" as string]: "16px", marginBottom: 8 }}>
          <Link to="/knowledge" className="footer-link">Knowledge base</Link>
          <ThemeToggle />
        </div>
        Clinical decision-support prototype, not a certified medical device. In an emergency call 911 / 103.
      </footer>
    </TrackProvider>
  );
}

export function initials(name: string): string {
  const words = name.replace(/\(.*\)/, "").replace(/^(Dr\.|Triage Nurse)\s*/i, "").trim().split(/\s+/);
  return words.slice(-2).map((w) => w[0] ?? "").join("").toUpperCase() || "?";
}
