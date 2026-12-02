import { IconArrowRight, IconCodeCircle2, IconLanguage, IconListCheck, IconRoute, IconScale } from "@tabler/icons-react";
import { Fragment } from "react";
import type { BookingResponse, TriageResponse } from "../api/types";

const ROUTE_LABEL: Record<string, string> = {
  EMERGENCY_INTERCEPT: "Intercepted", CLINICIAN_CALLBACK: "Call-back", NURSE_REVIEW: "Nurse review",
  FAST_TRACK: "Fast-track", STANDARD_BOOKING: "Booked", ROUTINE_BOOKING: "Booked",
};

const LANG = { hy: "Armenian", ru: "Russian", en: "English", unknown: "Unknown" } as Record<string, string>;

export function languageLabel(l: TriageResponse["language"]): string {
  const name = LANG[l.detected] ?? l.detected;
  return l.romanized ? `${name} (Latin letters)` : l.mixed ? `${name} (mixed)` : name;
}

/** The assignment's pipeline, made visible for one request. */
export function PipelineSteps({ result, booking }: { result: TriageResponse; booking?: BookingResponse | null }) {
  const steps = [
    { icon: IconLanguage, label: "Language", value: languageLabel(result.language) },
    { icon: IconCodeCircle2, label: "SNOMED CT", value: `${result.findings.length} finding${result.findings.length === 1 ? "" : "s"}` },
    { icon: IconListCheck, label: "Rules fired", value: String(result.fired_rules.length) },
    { icon: IconScale, label: "Priority", value: `P${result.priority.level} · ${result.priority.score}` },
    { icon: IconRoute, label: "Routing", value: booking ? ROUTE_LABEL[booking.routing.action] ?? booking.routing.action : "Not booked" },
  ];
  return (
    <div className="pipeline" role="group" aria-label="Processing pipeline">
      {steps.map((s, i) => (
        <Fragment key={s.label}>
          {i > 0 && <IconArrowRight size={14} className="pipeline-arrow" aria-hidden />}
          <div className="pipeline-step">
            <span className="pipeline-icon"><s.icon size={16} aria-hidden /></span>
            <div style={{ minWidth: 0 }}>
              <div className="pipeline-label">{s.label}</div>
              <div className="xs semibold s-truncate">{s.value}</div>
            </div>
          </div>
        </Fragment>
      ))}
    </div>
  );
}
