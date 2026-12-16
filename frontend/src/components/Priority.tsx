import type { AlertPriority, Lang, Level } from "../api/types";
import { LEVEL_TEXT } from "../i18n/patient";
import { REASONING } from "../i18n/reasoning";
import { PRIORITY_LEVEL } from "../theme/theme";

// The font never drops below 19 px bold, which counts as large text for WCAG contrast (3:1).
export function LevelBadge({ level, size = 44, lang }: { level: Level; size?: number; lang: Lang }) {
  return (
    <span className="level-badge" data-level={level} role="img"
      aria-label={`${REASONING.priority[lang]} ${level}: ${LEVEL_TEXT[level].title[lang]}`}
      style={{ width: size, height: size, fontSize: Math.max(size * 0.36, 19) }}>
      P{level}
    </span>
  );
}

export function PriorityBadge({ priority }: { priority: AlertPriority }) {
  return <span className="prio-badge" data-level={PRIORITY_LEVEL[priority]}>{priority}</span>;
}
