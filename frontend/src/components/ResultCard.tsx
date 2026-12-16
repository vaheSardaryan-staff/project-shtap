import {
  IconAlertTriangle, IconBolt, IconCalendarCheck, IconCheck, IconCopy, IconHandStop, IconHelpCircle, IconInfoCircle,
  IconListDetails, IconListSearch, IconPhoneCall, IconUserCheck, IconUserSearch,
} from "@tabler/icons-react";
import { MPAccordion, MPAccordionItem, MPButton, MPIconButton } from "material-plus-ui";
import { useState } from "react";
import type { BookingResponse, Lang, Level, TriageResponse } from "../api/types";
import {
  CHECK_URGENT_FACTS, CONDITION_LABEL, CONFLICT_TEXT, DETAIL_TEXT, LEVEL_TEXT, LOCALE, NEXT_STEPS, NOT_UNDERSTOOD, OUTCOME, RESULT_TEXT,
  REVIEW_REASON, t, UNDETERMINED, URGENT_CHECK,
} from "../i18n/patient";
import { formatAge } from "../i18n/age";
import { REASONING } from "../i18n/reasoning";
import { TRACK } from "../i18n/track";
import { FindingList } from "./FindingList";
import { HighlightedText } from "./HighlightedText";
import { PipelineSteps } from "./PipelineSteps";
import { withPhoneLinks } from "./Landing";
import { LevelBadge } from "./Priority";
import { ReasoningPanel } from "./ReasoningPanel";

type OutcomeKey = keyof typeof OUTCOME;

/** Each outcome borrows a level colour: the emergency is P1 red, a recorded request green, a hold yellow. */
const OUTCOME_STYLE: Record<Exclude<OutcomeKey, "CHECK">, { icon: typeof IconBolt; level: Level }> = {
  INTERCEPTED_EMERGENCY: { icon: IconHandStop, level: 1 },
  INTERCEPTED_CALLBACK: { icon: IconPhoneCall, level: 2 },
  PENDING_NURSE_REVIEW: { icon: IconUserSearch, level: 3 },
  FAST_TRACKED: { icon: IconBolt, level: 3 },
  CONFIRMED: { icon: IconCalendarCheck, level: 4 },
};

interface Props {
  result: TriageResponse;
  booking?: BookingResponse | null;
  lang: Lang;
  /** "Check status" on a recorded request: opens the tracker on its reference. */
  onTrack?: (reference: string) => void;
}

/** The reference is the patient's only handle on the request afterwards, so it is big, copyable and explained. */
function ReferenceBox({ reference, lang, onTrack }: { reference: string; lang: Lang; onTrack?: (reference: string) => void }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(reference);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      /* clipboard blocked: the number stays selectable */
    }
  };
  return (
    <div className="ref-box" data-testid="reference">
      <div className="ref-row">
        <div style={{ minWidth: 0 }}>
          <p className="xs muted">{RESULT_TEXT.reference[lang]}</p>
          <code className="ref-code">{reference}</code>
        </div>
        <MPIconButton variant="text" label={copied ? TRACK.copied[lang] : TRACK.copy[lang]}
          icon={copied ? <IconCheck size={18} /> : <IconCopy size={18} />} onClick={() => void copy()} />
      </div>
      <p className="xs">{TRACK.keep[lang]}</p>
      {onTrack && (
        <div>
          <MPButton variant="tonal" size="sm" startIcon={<IconListSearch size={16} />} onClick={() => onTrack(reference)}>
            {TRACK.follow[lang]}
          </MPButton>
        </div>
      )}
    </div>
  );
}

/** No current symptom recognised: the level is only the score's floor and must not be shown as a verdict. */
export function notRecognised(result: TriageResponse): boolean {
  return result.review_reasons.includes("no_recognised_symptoms");
}

export function ResultCard({ result, booking, lang, onTrack }: Props) {
  const p = result.priority;
  const key: OutcomeKey = booking ? booking.status : "CHECK";
  const outcome = OUTCOME[key];
  // Outcome → next action → explanation. An urgent check-only result leads with the instruction and has no booking prompt.
  // A check that recognised nothing asks for a better description instead of giving a verdict.
  const notUnderstood = key === "CHECK" && notRecognised(result);
  const urgentCheck = key === "CHECK" && !notUnderstood && (p.level === 1 || p.level === 2);
  const title = notUnderstood ? NOT_UNDERSTOOD.title[lang]
    : urgentCheck ? URGENT_CHECK[p.level as 1 | 2].title[lang] : outcome.title[lang];
  const facts = urgentCheck || notUnderstood ? CHECK_URGENT_FACTS[lang] : outcome.facts[lang];
  const style = notUnderstood ? { icon: IconHelpCircle, level: null }
    : key === "CHECK" ? { icon: urgentCheck ? IconAlertTriangle : IconInfoCircle, level: p.level } : OUTCOME_STYLE[key];
  const onHold = key === "PENDING_NURSE_REVIEW";
  // No timed wording on a paused booking: nothing tracks when, or whether, staff make contact.
  const showTarget = !onHold && key !== "INTERCEPTED_CALLBACK";
  // With nothing recognised, the level is only the score's floor: don't show the patient a "Non-urgent" verdict.
  const undetermined = (onHold || notUnderstood) && notRecognised(result);
  // A held P4/P5 request shows only the review notice: routine or self-care advice would contradict the hold.
  const advice = onHold && p.level >= 4 ? null : result.recommendation;
  const reasons = result.review_reasons.map((r) => REVIEW_REASON[r]?.[lang] ?? r).join("; ");
  const level = LEVEL_TEXT[p.level];
  const d = result.demographics;
  // Patient details, as the patient gave them (form or text), and which of them a rule actually used.
  const given = [
    d.age_years != null && `${RESULT_TEXT.ageValue[lang]} ${formatAge(d.age_years, lang, "bare")}`,
    d.sex && t(d.sex === "male" ? "male" : "female", lang),
    d.pregnant && t("pregnant", lang),
    d.postpartum && t("postpartum", lang),
    ...d.comorbidities.map((c) => CONDITION_LABEL[c]?.[lang] ?? c),
    result.vitals.temperature_c != null && `${RESULT_TEXT.temperatureValue[lang]} ${result.vitals.temperature_c} °C`,
  ].filter(Boolean) as string[];
  const used = [...new Set(result.fired_rules.flatMap((r) => r.patient_factors ?? []))];
  const conflicts = (d.conflicts ?? []).map((c) => (CONFLICT_TEXT[c]?.[lang] ?? c)
    .replace("{age}", d.age_years != null ? formatAge(d.age_years, lang, "bare") : ""));
  const slot = booking?.appointment
    ? new Date(booking.appointment.slot_start).toLocaleString(LOCALE[lang], {
      weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })
    : null;

  return (
    <div className="stack" style={{ ["--gap" as string]: "16px" }} data-testid="result">
      <div className="verdict" data-level={style.level ?? undefined} data-tone={style.level === null ? "neutral" : undefined}
        data-outcome={notUnderstood ? "NOT_UNDERSTOOD" : key}>
        <div className="row nowrap top" style={{ ["--gap" as string]: "12px" }}>
          <style.icon size={26} className="verdict-icon" aria-hidden />
          <div className="stack" style={{ ["--gap" as string]: "6px", minWidth: 0 }}>
            {/* Focus lands here once a request is sent, so a screen reader reads the outcome (the Send button is gone). */}
            <h3 id="result-outcome" tabIndex={-1} style={{ fontSize: 20 }}>{title}</h3>
            {!urgentCheck && <p className="small semibold">{facts}</p>}
            {advice && <p className="semibold" data-testid="advice">{advice}</p>}
            {urgentCheck && <p className="small semibold">{facts}</p>}
            {(onHold || (key === "CHECK" && result.requires_human_review)) && !undetermined && reasons && (
              <p className="small"><b>{RESULT_TEXT.humanCheck[lang]}</b> {reasons}.</p>
            )}
            {slot && <p className="small" style={{ marginTop: 4 }}>{RESULT_TEXT.suggestedTime[lang]}: <b>{slot}</b></p>}
          </div>
        </div>
      </div>

      {/* Before anything is booked: what to do now, and what "Request appointment" will really do at this level. */}
      {key === "CHECK" && !notUnderstood && (
        <section className="next-steps" aria-labelledby="next-steps-title" data-testid="next-steps">
          <h4 id="next-steps-title">{NEXT_STEPS.title[lang]}</h4>
          <ol>{NEXT_STEPS.steps[p.level][lang].map((s) => <li key={s}>{withPhoneLinks(s)}</li>)}</ol>
        </section>
      )}

      {booking && <ReferenceBox reference={booking.booking_id} lang={lang} onTrack={onTrack} />}

      <div className="panel">
        {undetermined ? (
          <div className="row nowrap" style={{ ["--gap" as string]: "12px" }} data-testid="urgency-undetermined">
            <IconHelpCircle size={32} style={{ flex: "none" }} aria-hidden />
            <div>
              <p className="small bold">{UNDETERMINED.title[lang]}</p>
              <p className="small muted">{notUnderstood ? UNDETERMINED.retry[lang] : UNDETERMINED.text[lang]}</p>
            </div>
          </div>
        ) : (
          <div className="row nowrap" style={{ ["--gap" as string]: "12px" }}>
            <LevelBadge level={p.level} size={36} lang={lang} />
            <div style={{ minWidth: 0 }}>
              <p className="small"><span className="muted">{RESULT_TEXT.urgency[lang]}: </span><b>{level.title[lang]}</b></p>
              {onHold && <p className="small muted">{RESULT_TEXT.provisional[lang]}</p>}
              {showTarget && <p className="small muted">{RESULT_TEXT.target[lang]} {level.target[lang]}</p>}
            </div>
          </div>
        )}
      </div>

      {given.length > 0 && !undetermined && (
        <div className="details-used" data-testid="patient-details" data-tone={conflicts.length ? "warn" : undefined}>
          {conflicts.length ? <IconAlertTriangle size={18} aria-hidden style={{ flex: "none", marginTop: 2 }} />
            : <IconUserCheck size={18} aria-hidden style={{ flex: "none", marginTop: 2 }} />}
          <div className="stack" style={{ ["--gap" as string]: "2px" }}>
            <p className="small"><span className="muted">{RESULT_TEXT.detailsTitle[lang]}: </span>{given.join(" · ")}</p>
            {conflicts.length > 0 && (
              <div data-testid="patient-conflicts" style={{ margin: "4px 0" }}>
                <p className="small bold">{RESULT_TEXT.conflictTitle[lang]}</p>
                <ul className="small" style={{ margin: "2px 0 0", paddingLeft: 18 }}>{conflicts.map((c) => <li key={c}>{c}</li>)}</ul>
                <p className="small">{RESULT_TEXT.conflictNote[lang]}</p>
              </div>
            )}
            {used.length > 0 ? (
              <p className="small"><b>{RESULT_TEXT.detailsUsed[lang]}</b> {used.map((f) => DETAIL_TEXT[f]?.[lang] ?? f).join(", ")}</p>
            ) : (
              <p className="small muted">{RESULT_TEXT.detailsUnused[lang]}</p>
            )}
          </div>
        </div>
      )}

      {undetermined ? (
        result.source_text && <HighlightedText text={result.source_text} highlights={result.highlights ?? []} lang={lang} />
      ) : (
        <div className="stack" style={{ ["--gap" as string]: "8px" }}>
          <p className="small semibold">{t("understood", lang)}</p>
          {result.source_text && <HighlightedText text={result.source_text} highlights={result.highlights ?? []} lang={lang} />}
          {result.findings.length > 0 ? <FindingList findings={result.findings} lang={lang} />
            : <p className="small muted">{t("nothingRecognised", lang)}</p>}
        </div>
      )}
      {result.negated_findings.length > 0 && (
        <div>
          <p className="small semibold" style={{ marginBottom: 6 }}>{t("notPresent", lang)}</p>
          <FindingList findings={result.negated_findings} variant="negated" lang={lang} />
        </div>
      )}
      {result.historical_findings.length > 0 && (
        <div>
          <p className="small semibold" style={{ marginBottom: 6 }}>{t("pastHistory", lang)}</p>
          <FindingList findings={result.historical_findings} variant="historical" lang={lang} />
        </div>
      )}

      <MPAccordion variant="outlined" headingLevel={3}>
        <MPAccordionItem value="how" startIcon={<IconListDetails size={18} />} title={RESULT_TEXT.howDecided[lang]}>
          <div className="stack" style={{ ["--gap" as string]: "16px" }}>
            {notUnderstood ? (
              <p className="small">{RESULT_TEXT.score[lang]}: <b>{REASONING.notAssessed[lang]}</b> {REASONING.noSymptoms[lang]}</p>
            ) : (
              <p className="small">
                {onHold ? REASONING.provisionalScore[lang] : RESULT_TEXT.score[lang]}: <b>{p.score}</b> / 100 · P{p.level} {level.title[lang]}
                {onHold && REASONING.notConfirmed[lang]}
              </p>
            )}
            <PipelineSteps result={result} booking={booking} lang={lang} />
            <div className="row" style={{ ["--gap" as string]: "16px" }}>
              <span className="xs muted">{REASONING.processed[lang].replace("{ms}", String(result.processing_ms))}</span>
            </div>
            <ReasoningPanel result={result} lang={lang} />
          </div>
        </MPAccordionItem>
      </MPAccordion>
    </div>
  );
}
