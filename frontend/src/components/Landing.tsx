import {
  IconAlertTriangle, IconBellRinging, IconHighlight, IconLogin, IconMessageCircle, IconPhoneCall, IconShieldCheck,
  IconStairsUp, IconTags,
} from "@tabler/icons-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import type { Lang, Level } from "../api/types";
import { LANDING, LEVEL_OUTCOME } from "../i18n/landing";
import { LEVEL_TEXT } from "../i18n/patient";
import { LevelBadge } from "./Priority";

type L = { lang: Lang };

/**
 * One sample message as Shtap reads it. The marks and levels are real engine output for these texts
 * (checked against TriageService), so the section shows the product rather than a mock-up.
 */
function DemoCard({ label, tone, level, children }: { label: string; tone: string; level: Level; children: ReactNode }) {
  return (
    <li className="demo-card" data-tone={tone}>
      <div className="demo-top">
        <span className="demo-lang"><span className="demo-dot" />{label}</span>
        <span className="demo-level" data-level={level}>P{level}</span>
      </div>
      <p className="demo-text">{children}</p>
    </li>
  );
}

export function DemoSection({ lang }: L) {
  return (
    <section className="landing-section" aria-labelledby="demo-title">
      <div className="section-head">
        <h2 id="demo-title">{LANDING.demoTitle[lang]}</h2>
        <p>{LANDING.demoSub[lang]}</p>
      </div>
      <ul className="demo-row">
        <DemoCard label={LANDING.demoHy[lang]} tone="red" level={1}>
          <mark className="hl" data-status="present">Կուրծքս ուժեղ ցավում</mark> է, տալիս է ձախ ձեռքիս
        </DemoCard>
        <DemoCard label={LANDING.demoLatin[lang]} tone="blue" level={4}>
          <mark className="hl" data-status="present">glukhs shat cavum</mark> a, <mark className="hl" data-status="negated">jermutyun</mark> chunem
        </DemoCard>
        <DemoCard label={LANDING.demoRu[lang]} tone="navy" level={5}>
          <mark className="hl" data-status="present">Кашель</mark> третий день, <mark className="hl" data-status="negated">температуры</mark> нет
        </DemoCard>
      </ul>
    </section>
  );
}

const STEPS = [
  { icon: IconMessageCircle, title: LANDING.step1, text: LANDING.step1Text, tone: "blue" },
  { icon: IconHighlight, title: LANDING.step2, text: LANDING.step2Text, tone: "navy" },
  { icon: IconPhoneCall, title: LANDING.step3, text: LANDING.step3Text, tone: "red" },
];

export function HowItWorks({ lang }: L) {
  return (
    <section id="how" className="landing-section" aria-labelledby="how-title">
      <div className="section-head">
        <h2 id="how-title">{LANDING.howTitle[lang]}</h2>
        <p>{LANDING.howSub[lang]}</p>
      </div>
      <ol className="steps">
        {STEPS.map((s, i) => (
          <li key={s.tone} className="step" data-tone={s.tone}>
            <span className="step-num" aria-hidden>{i + 1}</span>
            <span className="step-icon"><s.icon size={26} aria-hidden /></span>
            <h3>{s.title[lang]}</h3>
            <p>{s.text[lang]}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}

export function UrgencyScale({ lang }: L) {
  return (
    <section className="landing-section" aria-labelledby="scale-title">
      <div className="section-head">
        <h2 id="scale-title">{LANDING.scaleTitle[lang]}</h2>
        <p>{LANDING.scaleSub[lang]}</p>
      </div>
      <ul className="scale">
        {([1, 2, 3, 4, 5] as const).map((lvl) => (
          <li key={lvl} className="scale-item" data-level={lvl}>
            <LevelBadge level={lvl} size={44} />
            <h3>{LEVEL_TEXT[lvl].title[lang]}</h3>
            <p>{LEVEL_OUTCOME[lvl][lang]}</p>
          </li>
        ))}
      </ul>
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
    <section className="clinics" aria-labelledby="clinics-title">
      <div className="clinics-grid">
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

export function EmergencyNote({ lang }: L) {
  return (
    <aside className="emergency-note" aria-label="Emergency">
      <span className="emergency-icon"><IconAlertTriangle size={22} aria-hidden /></span>
      <div>
        <p className="semibold">{LANDING.emergency[lang]}</p>
        <p className="small">{LANDING.disclaimer[lang]}</p>
      </div>
    </aside>
  );
}
