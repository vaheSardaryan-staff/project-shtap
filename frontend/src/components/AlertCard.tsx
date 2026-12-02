import { Badge, Blockquote, Button, Card, Collapse, Group, RingProgress, Stack, Text, TextInput, Timeline, Tooltip } from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { IconCheck, IconChevronDown, IconHistory, IconUserCheck } from "@tabler/icons-react";
import { useEffect, useState } from "react";
import type { Alert, BookingStatus, StaffMember } from "../api/types";
import { humanize, PRIORITY_COLOR } from "../theme/theme";
import { PriorityBadge } from "./Priority";

function useNow(intervalMs: number): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);
  return now;
}

export function relativeTime(iso: string, now: number): string {
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function deadlineText(iso: string, now: number): { text: string; overdue: boolean } {
  const s = Math.round((new Date(iso).getTime() - now) / 1000);
  if (s <= 0) return { text: "escalating now", overdue: true };
  return { text: s < 120 ? `${s}s to acknowledge` : `${Math.ceil(s / 60)} min to acknowledge`, overdue: false };
}

const TIMEOUT_S = { CRITICAL: 60, HIGH: 300, NORMAL: 1800 } as const;

/** What happened to the patient's booking. Older alerts lack `booking_status`, so infer it from the alert. */
export function bookingStatusOf(alert: Alert): BookingStatus {
  if (alert.details.booking_status) return alert.details.booking_status;
  if (alert.title.startsWith("Nurse review")) return "PENDING_NURSE_REVIEW";
  return alert.priority === "CRITICAL" ? "INTERCEPTED_EMERGENCY" : alert.priority === "HIGH" ? "INTERCEPTED_CALLBACK" : "FAST_TRACKED";
}

/** Requests that stay open after acknowledgement: Shtap does not record the call-back or the review outcome. */
const STILL_OPEN: Partial<Record<BookingStatus, string>> = {
  INTERCEPTED_CALLBACK: "Patient request still open: Shtap does not record whether the patient was contacted.",
  PENDING_NURSE_REVIEW: "Patient request still open: the booking stays on hold; Shtap does not record the review outcome.",
};


interface Props {
  alert: Alert;
  staff: Map<string, StaffMember>;
  canAcknowledge: boolean;
  isMine: boolean;
  fresh: boolean;
  onAcknowledge: (alert: Alert, note: string) => Promise<void>;
}

export function AlertCard({ alert, staff, canAcknowledge, isMine, fresh, onAcknowledge }: Props) {
  const now = useNow(1000);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [historyOpen, { toggle }] = useDisclosure(false);
  const name = (id: string | null) => (id ? staff.get(id)?.name ?? id : "—");
  const done = alert.status === "ACKNOWLEDGED";
  const deadline = alert.ack_deadline && !done ? deadlineText(alert.ack_deadline, now) : null;
  const remaining = alert.ack_deadline ? Math.max(0, (new Date(alert.ack_deadline).getTime() - now) / 1000) : 0;
  const d = alert.details;
  const patientBits = [alert.patient_id, d.age_years != null && `${d.age_years} y`, d.pregnant && "pregnant",
    d.postpartum && "postpartum", d.language?.toUpperCase(), d.contact_phone].filter(Boolean);
  const [heading, ...flags] = alert.title.split(" · ");
  const bookingStatus = bookingStatusOf(alert);
  const actionLine: Record<BookingStatus, string> = {
    INTERCEPTED_EMERGENCY: "Booking stopped. The patient was told to call an ambulance.",
    INTERCEPTED_CALLBACK: d.contact_phone
      ? `Booking paused. Contact the patient: ${d.contact_phone}`
      : "Booking paused. Contact the patient: no phone number was given.",
    PENDING_NURSE_REVIEW: "Booking on hold until reviewed. No appointment was scheduled.",
    FAST_TRACKED: "Same-day appointment request recorded (suggested time, not a calendar booking).",
    CONFIRMED: "Appointment request recorded.",
  };

  const statusLine = {
    QUEUED: "Queued for dispatch…",
    DISPATCHED: `Sent to ${name(alert.assigned_to)}`,
    ESCALATED: `Escalated (step ${alert.escalation_step}) to ${name(alert.assigned_to)}`,
    UNASSIGNED: "Nobody on duty: not delivered yet",
    ACKNOWLEDGED: `Acknowledged by ${name(alert.acknowledged_by)}`,
  }[alert.status];

  const acknowledge = async () => {
    setBusy(true);
    setError(null);
    try {
      await onAcknowledge(alert, note);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="alert-card" padding="sm" data-mine={isMine && !done} data-done={done} data-fresh={fresh}
      style={{ ["--alert-color" as string]: `var(--mantine-color-${PRIORITY_COLOR[alert.priority]}-6)` }}
      aria-label={`${alert.priority} alert ${alert.title}`} component="article">
      <Group justify="space-between" wrap="nowrap" align="flex-start">
        <Stack gap={6} style={{ minWidth: 0 }}>
          <Group gap={6}>
            <PriorityBadge priority={alert.priority} />
            {isMine && !done && <Badge variant="light" color="brand" size="sm">assigned to you</Badge>}
            <Text size="xs" c="dimmed">{relativeTime(alert.created_at, now)}</Text>
          </Group>
          <Text fw={700} size="md">{heading}</Text>
          {flags.length > 0 && (
            <Group gap={4}>{flags.join(", ").split(", ").map((f) => <Badge key={f} variant="outline" color="gray" size="sm" tt="none">{humanize(f)}</Badge>)}</Group>
          )}
        </Stack>
        {deadline && (
          <Tooltip label={deadline.text}>
            <RingProgress size={58} thickness={5} roundCaps
              sections={[{ value: (remaining / TIMEOUT_S[alert.priority]) * 100, color: deadline.overdue ? "red" : PRIORITY_COLOR[alert.priority] }]}
              label={<Text ta="center" size="10px" fw={700}>{deadline.overdue ? "now" : remaining < 120 ? `${Math.round(remaining)}s` : `${Math.ceil(remaining / 60)}m`}</Text>} />
          </Tooltip>
        )}
      </Group>

      <Text size="sm" fw={600} mt={6} data-testid="alert-action">{actionLine[bookingStatus]}</Text>
      {patientBits.length > 0 && <Text size="sm" mt={6}><Text span c="dimmed">Patient </Text>{patientBits.join(" · ")}</Text>}
      {d.patient_text && (
        <Blockquote color={PRIORITY_COLOR[alert.priority]} p="xs" mt={6} fz="sm" style={{ fontStyle: "italic" }}>
          “{d.patient_text}”
        </Blockquote>
      )}
      {(d.findings?.length ?? 0) > 0 && (
        <Group gap={6} mt={6}>
          {d.findings!.map((f) => (
            <Badge key={f.sctid} variant="light" color="gray" size="md" tt="none" fw={500}
              rightSection={<Text span size="10px" c="dimmed">{f.sctid}</Text>}>{f.term}</Badge>
          ))}
        </Group>
      )}
      {!d.patient_text && !d.findings && <Text size="sm" c="dimmed" mt={6}>{alert.summary}</Text>}

      <Group gap={6} mt="xs">
        {done ? <IconCheck size={16} /> : <IconUserCheck size={16} />}
        <Text size="sm" c={done ? undefined : "dimmed"}>
          {statusLine}{deadline && <Text span c={deadline.overdue ? undefined : "dimmed"} className={deadline.overdue ? "text-danger" : undefined}> · {deadline.text}</Text>}
        </Text>
      </Group>

      {done && STILL_OPEN[bookingStatus] && (
        <Text size="sm" className="text-warning" fw={600} mt={4} data-testid="still-open">{STILL_OPEN[bookingStatus]}</Text>
      )}
      {!done && canAcknowledge && (
        <Group mt="xs" gap="xs" wrap="wrap">
          <TextInput size="xs" style={{ flex: "1 1 220px" }} placeholder="Note (optional), e.g. calling patient" value={note}
            maxLength={500} onChange={(e) => setNote(e.currentTarget.value)} aria-label="Note" />
          <Button size="xs" onClick={acknowledge} loading={busy} leftSection={<IconCheck size={14} />}>I’m handling this</Button>
        </Group>
      )}
      {error && <Text className="text-danger" size="sm" mt={6} role="alert">{error}</Text>}

      <Button variant="subtle" color="gray" size="compact-xs" mt={6} onClick={toggle} w="fit-content"
        leftSection={<IconHistory size={14} />} rightSection={<IconChevronDown size={12} style={{ transform: historyOpen ? "rotate(180deg)" : undefined }} />}>
        History ({alert.history.length})
      </Button>
      <Collapse expanded={historyOpen}>
        <Timeline active={alert.history.length - 1} bulletSize={14} lineWidth={2} mt="sm" color={PRIORITY_COLOR[alert.priority]}>
          {alert.history.map((e, i) => (
            <Timeline.Item key={`${e.at}-${i}`} title={<Text size="sm" fw={600}>{e.event}</Text>}>
              <Text size="xs" c="dimmed">{new Date(e.at).toLocaleTimeString()} · {e.detail}</Text>
            </Timeline.Item>
          ))}
        </Timeline>
      </Collapse>
    </Card>
  );
}
