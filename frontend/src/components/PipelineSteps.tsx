import { Box, Group, Paper, Text, ThemeIcon } from "@mantine/core";
import { IconArrowRight, IconCodeCircle2, IconLanguage, IconListCheck, IconRoute, IconScale } from "@tabler/icons-react";
import { Fragment } from "react";
import type { BookingResponse, TriageResponse } from "../api/types";
import { LEVEL_COLOR } from "../theme/theme";

const ROUTE_LABEL: Record<string, string> = {
  EMERGENCY_INTERCEPT: "Intercepted", CLINICIAN_CALLBACK: "Call-back", NURSE_REVIEW: "Nurse review",
  FAST_TRACK: "Fast-track", STANDARD_BOOKING: "Booked", ROUTINE_BOOKING: "Booked",
};

const LANG = { hy: "Armenian", ru: "Russian", en: "English", unknown: "Unknown" } as Record<string, string>;

/** The assignment's pipeline, made visible for one request. */
export function PipelineSteps({ result, booking }: { result: TriageResponse; booking?: BookingResponse | null }) {
  const steps = [
    { icon: IconLanguage, label: "Language", value: `${LANG[result.language.detected] ?? result.language.detected}${result.language.mixed ? " (mixed)" : ""}` },
    { icon: IconCodeCircle2, label: "SNOMED CT", value: `${result.findings.length} finding${result.findings.length === 1 ? "" : "s"}` },
    { icon: IconListCheck, label: "Rules fired", value: String(result.fired_rules.length) },
    { icon: IconScale, label: "Priority", value: `P${result.priority.level} · ${result.priority.score}`, color: LEVEL_COLOR[result.priority.level] },
    { icon: IconRoute, label: "Routing", value: booking ? ROUTE_LABEL[booking.routing.action] ?? booking.routing.action : "Not booked" },
  ];
  return (
    <Group gap={6} wrap="wrap" aria-label="Processing pipeline">
      {steps.map((s, i) => (
        <Fragment key={s.label}>
          {i > 0 && <Box visibleFrom="sm"><IconArrowRight size={14} style={{ display: "block", opacity: 0.4 }} /></Box>}
          <Paper withBorder p={8} radius="md" className="pipeline-step" miw={112}>
            <Group gap={6} wrap="nowrap">
              <ThemeIcon size={26} variant="light" color={s.color ?? "brand"} radius="sm"><s.icon size={16} /></ThemeIcon>
              <div style={{ minWidth: 0 }}>
                <Text size="10px" tt="uppercase" fw={700} c="dimmed" lh={1.2}>{s.label}</Text>
                <Text size="xs" fw={600} truncate>{s.value}</Text>
              </div>
            </Group>
          </Paper>
        </Fragment>
      ))}
    </Group>
  );
}
