import type { AlertPriority, Level } from "../api/types";
import { LEVEL_INFO, PRIORITY_LEVEL } from "../theme/theme";

// The font never drops below 19 px bold, which counts as large text for WCAG contrast (3:1).
export function LevelBadge({ level, size = 44 }: { level: Level; size?: number }) {
  return (
    <span className="level-badge" data-level={level} role="img" aria-label={`Priority ${level}: ${LEVEL_INFO[level].title}`}
      style={{ width: size, height: size, fontSize: Math.max(size * 0.36, 19) }}>
      P{level}
    </span>
  );
}

export function PriorityBadge({ priority }: { priority: AlertPriority }) {
  return <span className="prio-badge" data-level={PRIORITY_LEVEL[priority]}>{priority}</span>;
}
