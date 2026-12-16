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
import { browserLang, t } from "../i18n/patient";
import { REASONING } from "../i18n/reasoning";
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

function ThemeToggle({ lang }: { lang: Lang }) {
  const [scheme, toggle] = useScheme();
  return (
    <button type="button" className="footer-link" onClick={toggle}>
      {scheme === "dark" ? <IconSun size={14} aria-hidden /> : <IconMoon size={14} aria-hidden />}
      {scheme === "dark" ? LANDING.lightMode[lang] : LANDING.darkMode[lang]}
    </button>
  );
}

/**
 * Scrolls to a landing-page section. A menu that is still closing holds the page's scroll lock, and lifting
 * it can put the old scroll position back, so this waits (a few frames at most) until the lock is gone.
 */
function scrollToSection(id: string, frames = 30) {
  if (document.documentElement.hasAttribute("data-base-ui-scroll-locked") && frames > 0) {
    requestAnimationFrame(() => scrollToSection(id, frames - 1));
    return;
  }
  document.getElementById(id)?.scrollIntoView({ block: "start" });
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
    { id: "check", label: LANDING.cardTitle[lang], short: LANDING.navShortCheck[lang], icon: IconStethoscope },
    { id: "how", label: LANDING.howTitle[lang], short: LANDING.navShortHow[lang], icon: IconInfoCircle },
    { id: "levels", label: LANDING.navLevels[lang], short: LANDING.navShortLevels[lang], icon: IconGauge },
    { id: "clinics", label: LANDING.clinicsEyebrow[lang], short: LANDING.navShortClinics[lang], icon: IconBuildingHospital },
  ];
}

/** A landing-page section: a plain anchor on the landing page, a client-side link from any other page. */
function SectionLink({ id, className, onClick, children }: { id: string; className?: string; onClick?: () => void; children: ReactNode }) {
  const { pathname } = useLocation();
  return pathname === "/"
    ? <a href={`#${id}`} className={className} onClick={onClick}>{children}</a>
    : <Link to={`/#${id}`} className={className} onClick={onClick}>{children}</Link>;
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
  // From another page a section link navigates without a reload, and the browser only jumps to a #hash on a
  // full load: scroll there once the landing page has rendered. (On the landing page the links are plain anchors.)
  const lastPath = useRef<string | null>(null);
  useEffect(() => {
    const arrived = lastPath.current !== location.pathname;
    lastPath.current = location.pathname;
    if (arrived && location.hash) scrollToSection(decodeURIComponent(location.hash.slice(1)));
  }, [location.pathname, location.hash]);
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
  const showEmergency = !STAFF_PAGES.some((p) => location.pathname.startsWith(p));

  return (
    <TrackProvider>
      {/* Header, menu and footer speak the visitor's language; the page itself may be English (lang on <html>). */}
      <a href="#main" className="skip-link" lang={lang}>{LANDING.skip[lang]}</a>
      {/* One pinned block: what to do in an emergency, then the header. Neither scrolls away. */}
      <div className="site-top" ref={top} lang={lang}>
        {showEmergency && <EmergencyBar lang={browserLang()} />}
        <MPHeader className="app-header" position="static" variant="outlined" maxWidth="1280px"
          brand={
            <div className="row nowrap" style={{ ["--gap" as string]: "8px" }}>
              <Link to={user ? "/staff" : "/"} className="brand" aria-label={LANDING.home[lang]}>
                <img src="/logo.svg" alt="" width={36} height={36} style={{ display: "block", flex: "none" }} />
                <span className="brand-name">Shtap</span>
              </Link>
              {/* Same place and style for everyone; below 1024 px the menu button takes over. */}
              {user ? (
                <nav aria-label="Main" className="site-nav">
                  {links.map((l) => <NavLink key={l.to} to={l.to} end>{l.label}</NavLink>)}
                </nav>
              ) : (
                <nav aria-label={LANDING.sections[lang]} className="site-nav">
                  {sections.map((s) => <SectionLink key={s.id} id={s.id}>{s.short}</SectionLink>)}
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
                      <span className="cta-full">{LANDING.staffCta[lang]}</span>
                      <span className="cta-short" aria-hidden>{LANDING.staffShort[lang]}</span>
                    </Link>
                  )}
                </>
              )}
              <span className="menu-only">
                <MPIconButton variant="text" label={LANDING.openMenu[lang]} icon={<IconMenu2 size={22} />} onClick={() => setMenuOpen(true)} />
              </span>
            </div>
          } />
      </div>

      <MPDrawer side="right" open={menuOpen} onOpenChange={setMenuOpen} title="Shtap" extent={300} closeLabel={t("close", lang)}>
        <nav aria-label={LANDING.menu[lang]} className="mobile-nav" lang={lang}>
          {user ? links.map((l) => (
            <NavLink key={l.to} to={l.to} end className="nav-link"><l.icon size={18} aria-hidden />{l.label}</NavLink>
          )) : (
            <>
              {sections.map((s) => (
                <SectionLink key={s.id} id={s.id} className="nav-link" onClick={() => setMenuOpen(false)}>
                  <s.icon size={18} aria-hidden />{s.label}
                </SectionLink>
              ))}
              <Link to="/knowledge" className="nav-link"><IconBook2 size={18} aria-hidden />{REASONING.kb[lang]}</Link>
              <Link to="/login" className="nav-link"><IconLogin size={18} aria-hidden />{LANDING.staffCta[lang]}</Link>
            </>
          )}
        </nav>
      </MPDrawer>

      <main id="main" className={fullWidth ? "page page-full" : "page"}>{children}</main>
      <footer className="site-footer" lang={lang}>
        <div className="site-footer-inner">
          <div className="site-footer-grid">
            <div className="site-footer-brand">
              <Link to="/" className="brand" aria-label={LANDING.home[lang]}>
                <img src="/logo.svg" alt="" width={32} height={32} style={{ display: "block", flex: "none" }} />
                <span className="brand-name">Shtap</span>
              </Link>
              <p>{LANDING.footerAbout[lang]}</p>
            </div>
            <div>
              <h2>{LANDING.footerPatients[lang]}</h2>
              <ul>
                <li><SectionLink id="check">{LANDING.cardTitle[lang]}</SectionLink></li>
                <li><SectionLink id="levels">{LANDING.navLevels[lang]}</SectionLink></li>
                <li><Link to="/knowledge">{REASONING.kb[lang]}</Link></li>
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
              <ThemeToggle lang={lang} />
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
