import type { Highlight, Lang } from "../api/types";
import { t } from "../i18n/patient";

const STATUS_LABEL = { present: "hlPresent", negated: "hlNegated", historical: "hlHistorical" } as const;

/**
 * The patient's own message with the words each finding was read from marked: recognised symptoms tinted,
 * symptoms mentioned as absent struck through, past history underlined with dots.
 *
 * Offsets from the server count Unicode code points, so the text is split with `Array.from` rather than
 * indexed as UTF-16 (an emoji earlier in the message would otherwise shift every mark).
 */
export function HighlightedText({ text, highlights, lang }: { text: string; highlights: Highlight[]; lang: Lang }) {
  const chars = Array.from(text);
  const parts: React.ReactNode[] = [];
  let pos = 0;
  for (const h of [...highlights].sort((a, b) => a.start - b.start)) {
    if (h.start < pos || h.end > chars.length || h.end <= h.start) continue;   // defensive: no overlaps
    if (h.start > pos) parts.push(chars.slice(pos, h.start).join(""));
    const label = `${h.term}: ${t(STATUS_LABEL[h.status], lang)}${h.approximate ? ` (${t("hlApprox", lang)})` : ""}`;
    parts.push(
      <mark key={h.start} className="hl" data-status={h.status} data-approx={h.approximate || undefined} title={label}>
        {chars.slice(h.start, h.end).join("")}
      </mark>,
    );
    pos = h.end;
  }
  if (pos < chars.length) parts.push(chars.slice(pos).join(""));

  const statuses = (["present", "negated", "historical"] as const).filter((s) => highlights.some((h) => h.status === s));
  return (
    <figure className="hl-figure">
      <figcaption className="xs muted">{t("yourMessage", lang)}</figcaption>
      <blockquote className="hl-text" data-testid="highlighted-message">{parts}</blockquote>
      {statuses.length > 0 && (
        <div className="hl-legend xs muted" aria-hidden>
          {statuses.map((s) => <span key={s}><mark className="hl hl-swatch" data-status={s}>{"\u00a0".repeat(4)}</mark> {t(STATUS_LABEL[s], lang)}</span>)}
        </div>
      )}
    </figure>
  );
}
