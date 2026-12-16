import type { AlertPriority, Level } from "../api/types";

/** Alert priorities reuse the level palette: CRITICAL = P1 red, HIGH = P2 orange, NORMAL = P3 yellow. */
export const PRIORITY_LEVEL: Record<AlertPriority, Level> = { CRITICAL: 1, HIGH: 2, NORMAL: 3 };

/** Abbreviations that stay in capitals when a code is turned into words (ACS_PATHWAY → "ACS pathway"). */
const ACRONYMS = new Set(["acs", "sah", "ent", "copd", "gi", "ed", "icu"]);

export function humanize(code: string): string {
  const words = code.split("_").map((w) => (ACRONYMS.has(w.toLowerCase()) ? w.toUpperCase() : w.toLowerCase()));
  const s = words.join(" ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}
