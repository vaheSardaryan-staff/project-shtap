import { IconArrowRight, IconCodeCircle2, IconLanguage, IconListCheck, IconRoute, IconScale } from "@tabler/icons-react";
import { Fragment } from "react";
import type { BookingResponse, Lang, TriageResponse } from "../api/types";
import { findingCount, LANGUAGE_NAME, LATIN_LETTERS, MIXED, REASONING, ROUTE_TEXT } from "../i18n/reasoning";

export function languageLabel(l: TriageResponse["language"], lang: Lang = "en"): string {
  const name = LANGUAGE_NAME[l.detected]?.[lang] ?? l.detected;
  return l.romanized ? `${name} (${LATIN_LETTERS[lang]})` : l.mixed ? `${name} (${MIXED[lang]})` : name;
}

/** The assignment's pipeline, made visible for one request. */
export function PipelineSteps({ result, booking, lang = "en" }: { result: TriageResponse; booking?: BookingResponse | null; lang?: Lang }) {
  const action = booking?.routing.action;
  const steps = [
    { icon: IconLanguage, label: REASONING.language[lang], value: languageLabel(result.language, lang) },
    { icon: IconCodeCircle2, label: "SNOMED CT", value: findingCount(result.findings.length, lang) },
    { icon: IconListCheck, label: REASONING.rulesFired[lang], value: String(result.fired_rules.length) },
    { icon: IconScale, label: REASONING.priority[lang], value: `P${result.priority.level} · ${result.priority.score}` },
    { icon: IconRoute, label: REASONING.routing[lang], value: action ? ROUTE_TEXT[action]?.[lang] ?? action : REASONING.notBooked[lang] },
  ];
  return (
    <div className="pipeline" role="group" aria-label={REASONING.pipeline[lang]}>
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
