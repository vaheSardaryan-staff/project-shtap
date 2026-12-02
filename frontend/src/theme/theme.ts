import { createTheme, type MantineColorsTuple } from "@mantine/core";
import type { AlertPriority, Level } from "../api/types";

const brand: MantineColorsTuple = [
  "#e6f6f7", "#cfe9eb", "#a0d2d6", "#6db9c0", "#45a5ad", "#2b98a1", "#1a919b", "#047e87", "#007078", "#006168",
];

export const theme = createTheme({
  primaryColor: "brand",
  colors: { brand },
  primaryShade: { light: 7, dark: 7 },
  fontFamily: '"Inter Variable", system-ui, -apple-system, "Segoe UI", "Noto Sans Armenian", sans-serif',
  headings: { fontFamily: '"Inter Variable", system-ui, sans-serif', fontWeight: "700" },
  defaultRadius: "md",
  cursorType: "pointer",
  autoContrast: true,
  components: {
    Card: { defaultProps: { withBorder: true, radius: "lg", padding: "lg" } },
    Paper: { defaultProps: { radius: "lg" } },
    Button: { defaultProps: { radius: "md" } },
    Badge: { defaultProps: { radius: "sm" } },
  },
});

export const LEVEL_COLOR: Record<Level, string> = { 1: "red", 2: "orange", 3: "yellow", 4: "green", 5: "blue" };
export const PRIORITY_COLOR: Record<AlertPriority, string> = { CRITICAL: "red", HIGH: "orange", NORMAL: "yellow" };

export const LEVEL_INFO: Record<Level, { title: string; what: string; wait: string }> = {
  1: { title: "Emergency", what: "Life-threatening: needs help immediately", wait: "Immediately" },
  2: { title: "Very urgent", what: "A clinician must respond within 10 minutes", wait: "≤ 10 min" },
  3: { title: "Urgent", what: "Should be seen today, within about an hour", wait: "≤ 1 hour" },
  4: { title: "Standard", what: "A normal appointment within a few hours", wait: "≤ 4 hours" },
  5: { title: "Non-urgent", what: "Routine appointment or self-care", wait: "Routine" },
};

export function humanize(code: string): string {
  const s = code.replaceAll("_", " ").toLowerCase();
  return s.charAt(0).toUpperCase() + s.slice(1);
}
