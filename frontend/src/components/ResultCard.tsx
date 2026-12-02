import { Accordion, Box, Code, Group, Paper, Stack, Text, Title } from "@mantine/core";
import {
  IconBolt, IconCalendarCheck, IconHandStop, IconInfoCircle, IconListDetails, IconPhoneCall, IconUserSearch,
} from "@tabler/icons-react";
import type { BookingResponse, Lang, TriageResponse } from "../api/types";
import { LEVEL_TEXT, OUTCOME, RESULT_TEXT, REVIEW_REASON, t } from "../i18n/patient";
import { LEVEL_COLOR } from "../theme/theme";
import { FindingList } from "./FindingList";
import { PipelineSteps } from "./PipelineSteps";
import { LevelBadge } from "./Priority";
import { ReasoningPanel } from "./ReasoningPanel";

type OutcomeKey = keyof typeof OUTCOME;

const OUTCOME_STYLE: Record<Exclude<OutcomeKey, "CHECK">, { icon: typeof IconBolt; color: string }> = {
  INTERCEPTED_EMERGENCY: { icon: IconHandStop, color: "red" },
  INTERCEPTED_CALLBACK: { icon: IconPhoneCall, color: "orange" },
  PENDING_NURSE_REVIEW: { icon: IconUserSearch, color: "yellow" },
  FAST_TRACKED: { icon: IconBolt, color: "yellow" },
  CONFIRMED: { icon: IconCalendarCheck, color: "green" },
};

const LOCALE: Record<Lang, string> = { en: "en-GB", ru: "ru-RU", hy: "hy-AM" };

interface Props {
  result: TriageResponse;
  booking?: BookingResponse | null;
  lang: Lang;
}

export function ResultCard({ result, booking, lang }: Props) {
  const p = result.priority;
  const key: OutcomeKey = booking ? booking.status : "CHECK";
  const outcome = OUTCOME[key];
  const style = key === "CHECK" ? { icon: IconInfoCircle, color: LEVEL_COLOR[p.level] } : OUTCOME_STYLE[key];
  const onHold = key === "PENDING_NURSE_REVIEW";
  // No timed wording on a paused booking: nothing tracks when, or whether, staff make contact.
  const showTarget = !onHold && key !== "INTERCEPTED_CALLBACK";
  // A held P4/P5 request shows only the review notice: routine or self-care advice would contradict the hold.
  const advice = onHold && p.level >= 4 ? null : result.recommendation;
  const reasons = result.review_reasons.map((r) => REVIEW_REASON[r]?.[lang] ?? r).join("; ");
  const level = LEVEL_TEXT[p.level];
  const d = result.demographics;
  const context = [
    d.age_years != null && `age ${d.age_years}${(d.sources.age_years ?? "").startsWith("text") ? " (from text)" : ""}`,
    d.pregnant && "pregnant",
    d.postpartum && "recently gave birth",
    d.comorbidities.length > 0 && d.comorbidities.join(", ").replaceAll("_", " "),
    result.vitals.temperature_c != null && `${result.vitals.temperature_c} °C`,
  ].filter(Boolean);
  const slot = booking?.appointment
    ? new Date(booking.appointment.slot_start).toLocaleString(LOCALE[lang], {
      weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })
    : null;

  return (
    <Stack gap="md" data-testid="result">
      <Paper p="md" className="verdict" data-outcome={key} bg={`var(--mantine-color-${style.color}-light)`}
        style={{ ["--verdict-color" as string]: `var(--mantine-color-${style.color}-6)` }}>
        <Group gap="sm" wrap="nowrap" align="flex-start">
          <style.icon size={26} style={{ flex: "none", marginTop: 2 }} aria-hidden />
          <Stack gap={6} style={{ minWidth: 0 }}>
            <Title order={3} fz={20} lh={1.25}>{outcome.title[lang]}</Title>
            <Text size="sm" fw={500}>{outcome.facts[lang]}</Text>
            {advice && <Text size="md" fw={600} data-testid="advice">{advice}</Text>}
            {(onHold || (key === "CHECK" && result.requires_human_review)) && reasons && (
              <Text size="sm"><b>{RESULT_TEXT.humanCheck[lang]}</b> {reasons}.</Text>
            )}
            {booking && (
              <Group gap="lg" mt={4}>
                {slot && <Text size="sm">{RESULT_TEXT.suggestedTime[lang]}: <b>{slot}</b></Text>}
                <Text size="sm">{RESULT_TEXT.reference[lang]}: <Code>{booking.booking_id}</Code></Text>
              </Group>
            )}
          </Stack>
        </Group>
      </Paper>

      <Paper withBorder p="sm" radius="md">
        <Group gap="sm" wrap="nowrap">
          <LevelBadge level={p.level} size={36} />
          <div style={{ minWidth: 0 }}>
            <Text size="sm"><Text span c="dimmed">{RESULT_TEXT.urgency[lang]}: </Text><b>{level.title[lang]}</b></Text>
            {onHold && <Text size="sm" c="dimmed">{RESULT_TEXT.provisional[lang]}</Text>}
            {showTarget && <Text size="sm" c="dimmed">{RESULT_TEXT.target[lang]} {level.target[lang]}</Text>}
          </div>
        </Group>
      </Paper>

      <Box>
        <Text fw={600} size="sm" mb={6}>{t("understood", lang)}</Text>
        {result.findings.length > 0 ? <FindingList findings={result.findings} />
          : <Text size="sm" c="dimmed">{t("nothingRecognised", lang)}</Text>}
      </Box>
      {result.negated_findings.length > 0 && (
        <Box>
          <Text fw={600} size="sm" mb={6}>{t("notPresent", lang)}</Text>
          <FindingList findings={result.negated_findings} variant="negated" />
        </Box>
      )}
      {result.historical_findings.length > 0 && (
        <Box>
          <Text fw={600} size="sm" mb={6}>{t("pastHistory", lang)}</Text>
          <FindingList findings={result.historical_findings} variant="historical" />
        </Box>
      )}

      <Accordion variant="contained" radius="md">
        <Accordion.Item value="how">
          <Accordion.Control icon={<IconListDetails size={18} />}>{RESULT_TEXT.howDecided[lang]}</Accordion.Control>
          <Accordion.Panel>
            <Stack gap="md">
              <Text size="sm">{RESULT_TEXT.score[lang]}: <b>{p.score}</b> / 100 · P{p.level} {p.label}</Text>
              <PipelineSteps result={result} booking={booking} />
              <Group gap="lg">
                <Text size="xs" c="dimmed">Patient: {context.length ? context.join(" · ") : "no details given"}</Text>
                <Text size="xs" c="dimmed">Processed in {result.processing_ms} ms</Text>
              </Group>
              <ReasoningPanel result={result} />
            </Stack>
          </Accordion.Panel>
        </Accordion.Item>
      </Accordion>
    </Stack>
  );
}
