import type { AlertPriority, Level } from "../api/types";

export const LEVEL_COLOR: Record<Level, string> = { 1: "red", 2: "orange", 3: "yellow", 4: "green", 5: "blue" };
/** Alert priorities reuse the level palette: CRITICAL = P1 red, HIGH = P2 orange, NORMAL = P3 yellow. */
export const PRIORITY_LEVEL: Record<AlertPriority, Level> = { CRITICAL: 1, HIGH: 2, NORMAL: 3 };

export const LEVEL_INFO: Record<Level, { title: string; what: string; wait: string }> = {
  1: { title: "Emergency", what: "Life-threatening: needs help immediately", wait: "Immediately" },
  2: { title: "Very urgent", what: "A clinician must respond within 10 minutes", wait: "≤ 10 min" },
  3: { title: "Urgent", what: "Should be seen today, within about an hour", wait: "≤ 1 hour" },
  4: { title: "Standard", what: "A normal appointment within a few hours", wait: "≤ 4 hours" },
  5: { title: "Non-urgent", what: "Routine appointment or self-care", wait: "Routine" },
};

/** Abbreviations that stay in capitals when a code is turned into words (ACS_PATHWAY → "ACS pathway"). */
const ACRONYMS = new Set(["acs", "sah", "ent", "copd", "gi", "ed", "icu"]);

export function humanize(code: string): string {
  const words = code.split("_").map((w) => (ACRONYMS.has(w.toLowerCase()) ? w.toUpperCase() : w.toLowerCase()));
  const s = words.join(" ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}
