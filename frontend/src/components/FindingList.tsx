import { MPTooltip } from "material-plus-ui";
import type { Finding, Lang } from "../api/types";
import { FINDING_TEXT, MODIFIER_TEXT } from "../i18n/patient";
import { Tag } from "./ui";

type Variant = "present" | "negated" | "historical";

interface Props {
  findings: Finding[];
  variant?: Variant;
  /** Language of the result: modifier tags ("severe", "radiating") are shown in it. */
  lang?: Lang;
}

export function FindingList({ findings, variant = "present", lang = "en" }: Props) {
  return (
    <div className="row">
      {findings.map((f) => {
        const tip = variant === "negated" ? `${FINDING_TEXT.negatedBy[lang]} “${f.negation_cue}”`
          : variant === "historical" ? `${FINDING_TEXT.pastHistory[lang]} “${f.temporal_cue}”`
          : `SNOMED CT ${f.sctid} · ${f.fsn} · “${f.evidence}”`;
        const extra = variant === "historical" ? f.temporal_cue
          : f.modifiers.length ? f.modifiers.map((m) => MODIFIER_TEXT[m]?.[lang] ?? m).join(" · ")
          : f.source === "semantic" ? FINDING_TEXT.approx[lang] : null;
        return (
          <MPTooltip key={f.key} content={tip}>
            <Tag tone={variant === "present" ? "brand" : "neutral"} outline={variant !== "present"}
              className={variant === "negated" ? "negated" : undefined} tabIndex={0}>
              {f.term}
              {extra && <span className={`tag-extra${f.source === "semantic" && variant === "present" && !f.modifiers.length ? " text-warning" : ""}`}>{extra}</span>}
            </Tag>
          </MPTooltip>
        );
      })}
    </div>
  );
}
