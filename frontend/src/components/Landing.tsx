import { IconAlertTriangle, IconBellRinging, IconLogin, IconPhoneCall, IconShieldCheck, IconStairsUp, IconTags } from "@tabler/icons-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import type { Lang, Level } from "../api/types";
import { LANDING, LEVEL_OUTCOME } from "../i18n/landing";
import { LEVEL_TEXT } from "../i18n/patient";
import { LevelBadge } from "./Priority";

type L = { lang: Lang };

/**
 * One sample message as Shtap reads it. The marks and levels are real engine output for these texts
 * (checked against TriageService), so the section shows the product rather than a mock-up.
 */
function DemoCard({ label, level, children }: { label: string; level: Level; children: ReactNode }) {
  return (
    <li className="demo-card">
      <div className="demo-top">
        <span className="demo-lang">{label}</span>
        <span className="demo-level" data-level={level}>P{level}</span>
      </div>
      <p className="demo-text">{children}</p>
    </li>
  );
}

export function DemoSection({ lang }: L) {
  return (
    <section id="how" className="landing-section" aria-labelledby="demo-title">
      <div className="section-inner">
      <div className="section-head">
        <p className="section-eyebrow">{LANDING.howTitle[lang]}</p>
        <h2 id="demo-title">{LANDING.demoTitle[lang]}</h2>
        <p>{LANDING.demoSub[lang]}</p>
      </div>
      <ul className="demo-row">
        <DemoCard label={LANDING.demoHy[lang]} level={1}>
          <mark className="hl" data-status="present">Կուրծքս ուժեղ ցավում</mark> է, տալիս է ձախ ձեռքիս
        </DemoCard>
        <DemoCard label={LANDING.demoLatin[lang]} level={4}>
          <mark className="hl" data-status="present">glukhs shat cavum</mark> a, <mark className="hl" data-status="negated">jermutyun</mark> chunem
        </DemoCard>
        <DemoCard label={LANDING.demoRu[lang]} level={5}>
          <mark className="hl" data-status="present">Кашель</mark> третий день, <mark className="hl" data-status="negated">температуры</mark> нет
        </DemoCard>
      </ul>
      </div>
    </section>
  );
}

const STEPS = [
  { title: LANDING.step1, text: LANDING.step1Text },
  { title: LANDING.step2, text: LANDING.step2Text },
  { title: LANDING.step3, text: LANDING.step3Text },
];

/** How it works, in three numbered lines under the hero headline. */
export function HeroSteps({ lang }: L) {
  return (
    <ol className="hero-steps" aria-label={LANDING.howTitle[lang]}>
      {STEPS.map((s, i) => (
        <li key={s.title.en} className="hero-step">
          <span className="hero-step-num" aria-hidden>{i + 1}</span>
          <div>
            <h3>{s.title[lang]}</h3>
            <p>{s.text[lang]}</p>
          </div>
        </li>
      ))}
    </ol>
  );
}

export function UrgencyScale({ lang }: L) {
  return (
    <section id="levels" className="landing-section" aria-labelledby="scale-title">
      <div className="section-inner">
      <div className="section-head">
        <p className="section-eyebrow">{LANDING.navLevels[lang]}</p>
        <h2 id="scale-title">{LANDING.scaleTitle[lang]}</h2>
        <p>{LANDING.scaleSub[lang]}</p>
      </div>
      <ul className="scale">
        {([1, 2, 3, 4, 5] as const).map((lvl) => (
          <li key={lvl} className="scale-item" data-level={lvl}>
            <LevelBadge level={lvl} size={40} lang={lang} />
            <h3>{LEVEL_TEXT[lvl].title[lang]}</h3>
            <p>{LEVEL_OUTCOME[lvl][lang]}</p>
          </li>
        ))}
      </ul>
      </div>
    </section>
  );
}

const FEATURES = [
  { icon: IconBellRinging, title: LANDING.f1, text: LANDING.f1Text },
  { icon: IconStairsUp, title: LANDING.f2, text: LANDING.f2Text },
  { icon: IconTags, title: LANDING.f3, text: LANDING.f3Text },
  { icon: IconShieldCheck, title: LANDING.f4, text: LANDING.f4Text },
];

export function ForClinics({ lang }: L) {
  return (
    <section id="clinics" className="clinics landing-section" aria-labelledby="clinics-title">
      <div className="section-inner clinics-grid">
        <div>
          <span className="eyebrow-pill">{LANDING.clinicsEyebrow[lang]}</span>
          <h2 id="clinics-title" className="clinics-title">{LANDING.clinicsTitle[lang]}</h2>
          <Link to="/login" className="btn-white"><IconLogin size={18} aria-hidden />{LANDING.staffCta[lang]}</Link>
        </div>
        <ul className="features">
          {FEATURES.map((f) => (
            <li key={f.title.en} className="feature">
              <span className="feature-icon"><f.icon size={22} aria-hidden /></span>
              <div>
                <h3>{f.title[lang]}</h3>
                <p>{f.text[lang]}</p>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

/** "call {103} or {112}" with each number a phone link. */
export function withPhoneLinks(text: string) {
  return text.split(/(\{\d+\})/).map((part, i) => {
    const number = /^\{(\d+)\}$/.exec(part)?.[1];
    return number ? <a key={i} href={`tel:${number}`}>{number}</a> : <span key={i}>{part}</span>;
  });
}

/**
 * Solid red bar on public pages, pinned above the header: what to do in an emergency, before anything else.
 * The two numbers are call buttons (tap to call on a phone); their service names and "free, 24/7" drop out
 * on narrow screens so the bar stays one line.
 */
export function EmergencyBar({ lang }: L) {
  const call = (number: string, label: string) => (
    <a className="emergency-call" href={`tel:${number}`}
      aria-label={LANDING.callNumber[lang].replace("{n}", number).replace("{label}", label)}>
      <IconPhoneCall size={15} aria-hidden />
      <b>{number}</b>
      <span className="emergency-call-label">{label}</span>
    </a>
  );
  return (
    <aside className="emergency-bar" aria-label={LANDING.footerEmergency[lang]}>
      <div className="emergency-bar-inner">
        <span className="emergency-lead">
          <IconAlertTriangle size={17} aria-hidden />
          <span className="hide-xs">{LANDING.emergencyLead[lang]}</span>
          <span className="show-xs">{LANDING.emergencyLeadShort[lang]}</span>
        </span>
        <span className="emergency-calls">
          {call("103", LANDING.ambulance[lang])}
          {call("112", LANDING.rescue[lang])}
        </span>
        <span className="emergency-free">{LANDING.emergencyFree[lang]}</span>
      </div>
    </aside>
  );
}
