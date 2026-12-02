import { Badge, ThemeIcon } from "@mantine/core";
import type { AlertPriority, Level } from "../api/types";
import { LEVEL_COLOR, LEVEL_INFO } from "../theme/theme";

// The font never drops below 19 px bold, which counts as large text for WCAG contrast (3:1).
export function LevelBadge({ level, size = 44 }: { level: Level; size?: number }) {
  return (
    <ThemeIcon size={size} radius="md" color={LEVEL_COLOR[level]} variant="filled"
      aria-label={`Priority ${level}: ${LEVEL_INFO[level].title}`}
      style={{ fontWeight: 800, fontSize: Math.max(size * 0.36, 19) }}>
      P{level}
    </ThemeIcon>
  );
}

// Explicit text colours: WCAG AA needs ≥ 4.5:1, which white on orange/yellow does not reach.
const BADGE_STYLE: Record<AlertPriority, { color: string; c: string }> = {
  CRITICAL: { color: "red.8", c: "white" },
  HIGH: { color: "orange.5", c: "dark.9" },
  NORMAL: { color: "yellow.4", c: "dark.9" },
};

export function PriorityBadge({ priority }: { priority: AlertPriority }) {
  const style = BADGE_STYLE[priority];
  return <Badge color={style.color} c={style.c} variant="filled" size="sm" autoContrast={false}>{priority}</Badge>;
}
