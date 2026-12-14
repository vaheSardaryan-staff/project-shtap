import {
  IconBook2, IconBuildingHospital, IconChevronDown, IconGauge, IconHeartbeat, IconInfoCircle, IconLayoutDashboard, IconLogin,
  IconLogout, IconMenu2, IconMoon, IconShieldCheck, IconStethoscope, IconSun,
} from "@tabler/icons-react";
import { MPDrawer, MPHeader, MPIconButton, MPMenu, MPMenuItem } from "material-plus-ui";
import { startTransition, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router";
import { api } from "../api/client";
import type { Lang } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { useScheme } from "../theme/scheme";
import { LANDING } from "../i18n/landing";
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

type NavItem = { to: string; label: string; icon: typeof IconBook2 };

/**
 * Signed-in staff: the working pages first (the queue, then the audit log for administrators), then the
 * reference (knowledge base), then the public page they also look after.
 */
function staffLinks(role: string | undefined): NavItem[] {
  return [
    { to: "/staff", label: "Alert queue", icon: IconLayoutDashboard },
    ...(role === "admin" ? [{ to: "/audit", label: "Audit log", icon: IconShieldCheck }] : []),
    { to: "/knowledge", label: "Knowledge base", icon: IconBook2 },
    { to: "/", label: "Symptom checker", icon: IconHeartbeat },
  ];
}

/** Visitors: the landing page's own sections, in the order they appear on it. */
function sectionLinks(lang: Lang) {
  return [
    { id: "check", label: LANDING.cardTitle[lang], icon: IconStethoscope },
    { id: "how", label: LANDING.howTitle[lang], icon: IconInfoCircle },
    { id: "levels", label: LANDING.navLevels[lang], icon: IconGauge },
    { id: "clinics", label: LANDING.clinicsEyebrow[lang], icon: IconBuildingHospital },
  ];
}

/** Staff work pages do without the patient-facing emergency bar; every other page keeps it. */
const STAFF_PAGES = ["/staff", "/audit"];

export function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const top = useRef<HTMLDivElement>(null);

  useEffect(() => setMenuOpen(false), [location.pathname]);
  // The pinned bar and header change height (the bar wraps, the window narrows): anchors and scrollIntoView
  // keep their targets clear of them through `scroll-padding-top`, which reads this variable (brand.css).
  useLayoutEffect(() => {
    const el = top.current;
    if (!el) return;
    const set = () => document.documentElement.style.setProperty("--sticky-h", `${el.offsetHeight}px`);
    set();
    const observer = new ResizeObserver(set);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const lang: Lang = user ? "en" : browserLang();
  const links = staffLinks(user?.role);
  const sections = sectionLinks(lang);
  // The landing page and sign-in use the full width (the hero photograph); staff pages keep the centred column.
  const fullWidth = location.pathname === "/" || location.pathname === "/login";
  const onLanding = location.pathname === "/";
  const href = (id: string) => (onLanding ? `#${id}` : `/#${id}`);
  const showEmergency = !STAFF_PAGES.some((p) => location.pathname.startsWith(p));

  return (
    <TrackProvider>
      <a href="#main" className="skip-link">Skip to main content</a>
      {/* One pinned block: what to do in an emergency, then the header. Neither scrolls away. */}
      <div className="site-top" ref={top}>
        {showEmergency && <EmergencyBar lang={browserLang()} />}
        <MPHeader className="app-header" position="static" variant="outlined" maxWidth="1280px"
          brand={
            <div className="row nowrap" style={{ ["--gap" as string]: "8px" }}>
              <Link to={user ? "/staff" : "/"} className="brand" aria-label="Shtap home">
                <img src="/logo.svg" alt="" width={36} height={36} style={{ display: "block", flex: "none" }} />
                <span className="brand-name">Shtap</span>
              </Link>
              {/* Same place and style for everyone; below 1024 px the menu button takes over. */}
              {user ? (
                <nav aria-label="Main" className="site-nav">
                  {links.map((l) => <NavLink key={l.to} to={l.to} end>{l.label}</NavLink>)}
                </nav>
              ) : (
                <nav aria-label="Sections" className="site-nav">
                  {sections.map((s) => <a key={s.id} href={href(s.id)}>{s.label}</a>)}
                </nav>
              )}
            </div>
          }
          actions={
            <div className="row nowrap" style={{ ["--gap" as string]: "8px" }}>
              {user ? (
                <>
                  <ServerStatus />
                  <MPMenu align="end" trigger={
                    <button type="button" className="account-btn" aria-label="Account menu">
                      <span className="avatar-initials" data-on="true" aria-hidden>{initials(user.display_name)}</span>
                      <span className="account-name" style={{ textAlign: "left" }}>
                        <span className="small semibold s-truncate" style={{ display: "block", maxWidth: 200 }}>{user.display_name}</span>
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
                </>
              ) : (
                <>
                  {/* For patients: staff follow requests on the dashboard. */}
                  <TrackButton />
                  {location.pathname !== "/login" && (
                    <Link to="/login" className="pill-link" aria-label={LANDING.staffCta[lang]}>
                      <span className="hide-xs">{LANDING.staffCta[lang]}</span>
                      <span className="show-xs" aria-hidden>{LANDING.staffShort[lang]}</span>
                    </Link>
                  )}
                </>
              )}
              <span className="menu-only">
                <MPIconButton variant="text" label="Open menu" icon={<IconMenu2 size={22} />} onClick={() => setMenuOpen(true)} />
              </span>
            </div>
          } />
      </div>

      <MPDrawer side="right" open={menuOpen} onOpenChange={setMenuOpen} title="Shtap" extent={300}>
        <nav aria-label="Mobile" className="mobile-nav">
          {user ? links.map((l) => (
            <NavLink key={l.to} to={l.to} end className="nav-link"><l.icon size={18} aria-hidden />{l.label}</NavLink>
          )) : (
            <>
              {sections.map((s) => (
                <a key={s.id} href={href(s.id)} className="nav-link" onClick={() => setMenuOpen(false)}>
                  <s.icon size={18} aria-hidden />{s.label}
                </a>
              ))}
              <Link to="/knowledge" className="nav-link"><IconBook2 size={18} aria-hidden />Knowledge base</Link>
              <Link to="/login" className="nav-link"><IconLogin size={18} aria-hidden />{LANDING.staffCta[lang]}</Link>
            </>
          )}
        </nav>
      </MPDrawer>

      <main id="main" className={fullWidth ? "page page-full" : "page"}>{children}</main>
      <footer className="site-footer">
        <div className="site-footer-inner">
          <div className="site-footer-grid">
            <div className="site-footer-brand">
              <Link to="/" className="brand" aria-label="Shtap home page">
                <img src="/logo.svg" alt="" width={32} height={32} style={{ display: "block", flex: "none" }} />
                <span className="brand-name">Shtap</span>
              </Link>
              <p>{LANDING.footerAbout[lang]}</p>
            </div>
            <div>
              <h2>{LANDING.footerPatients[lang]}</h2>
              <ul>
                <li><a href={href("check")}>{LANDING.cardTitle[lang]}</a></li>
                <li><a href={href("levels")}>{LANDING.navLevels[lang]}</a></li>
                <li><Link to="/knowledge">Knowledge base</Link></li>
                {!user && <li><Link to="/login">{LANDING.staffCta[lang]}</Link></li>}
              </ul>
            </div>
            <div>
              <h2>{LANDING.footerEmergency[lang]}</h2>
              <ul>
                <li><a href="tel:103" className="footer-tel">103</a></li>
                <li><a href="tel:112" className="footer-tel">112</a></li>
              </ul>
            </div>
          </div>
          <div className="site-footer-bottom">
            <span>{LANDING.disclaimer[lang]}</span>
            <span className="row" style={{ ["--gap" as string]: "16px" }}>
              <span>© 2026 V. Sardaryan · A. Hayrapetyan · UFAR</span>
              <ThemeToggle />
            </span>
          </div>
        </div>
      </footer>
    </TrackProvider>
  );
}

export function initials(name: string): string {
  const words = name.replace(/\(.*\)/, "").replace(/^(Dr\.|Triage Nurse)\s*/i, "").trim().split(/\s+/);
  return words.slice(-2).map((w) => w[0] ?? "").join("").toUpperCase() || "?";
}
