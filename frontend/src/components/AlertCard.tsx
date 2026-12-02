import { IconCheck, IconHistory, IconUserCheck } from "@tabler/icons-react";
import {
  MPButton, MPCard, MPCollapsible, MPProgressCircular, MPTextField, MPTimeline, MPTimelineItem, MPTooltip,
} from "material-plus-ui";
import { useEffect, useState } from "react";
import type { Alert, BookingStatus, StaffMember } from "../api/types";
import { humanize, PRIORITY_LEVEL } from "../theme/theme";
import { PriorityBadge } from "./Priority";
import { Tag } from "./ui";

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

/** Acknowledged, but the patient's request is still unresolved (a call-back or a review). */
export function isInProgress(alert: Alert): boolean {
  return alert.status === "ACKNOWLEDGED" && bookingStatusOf(alert) in STILL_OPEN;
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
  const name = (id: string | null) => (id ? staff.get(id)?.name ?? id : "—");
  const done = alert.status === "ACKNOWLEDGED";
  const deadline = alert.ack_deadline && !done ? deadlineText(alert.ack_deadline, now) : null;
  const remaining = alert.ack_deadline ? Math.max(0, (new Date(alert.ack_deadline).getTime() - now) / 1000) : 0;
  const d = alert.details;
  const patientBits = [d.contact_name, alert.patient_id, d.age_years != null && `${d.age_years} y`, d.pregnant && "pregnant",
    d.postpartum && "postpartum", d.language && `${d.language.toUpperCase()}${d.romanized ? " (Latin letters)" : ""}`,
    d.contact_phone].filter(Boolean);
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
    <MPCard className="alert-card" data-level={PRIORITY_LEVEL[alert.priority]} data-mine={isMine && !done} data-done={done} data-fresh={fresh}
      render={<article aria-label={`${alert.priority} alert ${alert.title}`} />}>
      <div className="row nowrap top between">
        <div className="stack" style={{ ["--gap" as string]: "6px", minWidth: 0 }}>
          <div className="row" style={{ ["--gap" as string]: "6px" }}>
            <PriorityBadge priority={alert.priority} />
            {isMine && !done && <Tag tone="brand" small>assigned to you</Tag>}
            <span className="xs muted">{relativeTime(alert.created_at, now)}</span>
          </div>
          <h3 style={{ fontSize: 16 }}>{heading}</h3>
          {flags.length > 0 && (
            <div className="row" style={{ ["--gap" as string]: "4px" }}>
              {flags.join(", ").split(", ").map((f) => <Tag key={f} outline small style={{ textTransform: "none" }}>{humanize(f)}</Tag>)}
            </div>
          )}
        </div>
        {deadline && (
          <MPTooltip content={deadline.text}>
            <div className="deadline-ring" tabIndex={0}>
              <MPProgressCircular size="lg" color={deadline.overdue ? "error" : "primary"} hideLabel label="Time left to acknowledge"
                value={(remaining / TIMEOUT_S[alert.priority]) * 100} />
              <span className="ring-label" aria-hidden>
                {deadline.overdue ? "now" : remaining < 120 ? `${Math.round(remaining)}s` : `${Math.ceil(remaining / 60)}m`}
              </span>
            </div>
          </MPTooltip>
        )}
      </div>

      <p className="small semibold" style={{ marginTop: 6 }} data-testid="alert-action">{actionLine[bookingStatus]}</p>
      {patientBits.length > 0 && <p className="small" style={{ marginTop: 6 }}><span className="muted">Patient </span>{patientBits.join(" · ")}</p>}
      {d.patient_text && <blockquote className="quote">“{d.patient_text}”</blockquote>}
      {d.romanized && d.read_as && <p className="xs muted" style={{ marginTop: 4 }}>Read as: <span lang={d.language}>{d.read_as}</span></p>}
      {(d.findings?.length ?? 0) > 0 && (
        <div className="row" style={{ ["--gap" as string]: "6px", marginTop: 8 }}>
          {d.findings!.map((f) => (
            <Tag key={f.sctid}>{f.term}<span className="tag-extra">{f.sctid}</span></Tag>
          ))}
        </div>
      )}
      {!d.patient_text && !d.findings && <p className="small muted" style={{ marginTop: 6 }}>{alert.summary}</p>}

      <div className="row nowrap top" style={{ ["--gap" as string]: "6px", marginTop: 10 }}>
        {done ? <IconCheck size={16} aria-hidden style={{ flex: "none", marginTop: 3 }} /> : <IconUserCheck size={16} aria-hidden style={{ flex: "none", marginTop: 3 }} />}
        <p className={`small${done ? "" : " muted"}`}>
          {statusLine}{deadline && <span className={deadline.overdue ? "text-danger semibold" : "muted"}> · {deadline.text}</span>}
        </p>
      </div>

      {done && STILL_OPEN[bookingStatus] && (
        <p className="small text-warning semibold" style={{ marginTop: 4 }} data-testid="still-open">{STILL_OPEN[bookingStatus]}</p>
      )}
      {!done && canAcknowledge && (
        <div className="row" style={{ ["--gap" as string]: "8px", marginTop: 10 }}>
          <div style={{ flex: "1 1 220px" }}>
            <MPTextField size="sm" aria-label="Note" placeholder="Note (optional), e.g. calling patient" value={note}
              maxLength={500} onChange={setNote} fullWidth />
          </div>
          <MPButton size="sm" onClick={acknowledge} loading={busy} startIcon={<IconCheck size={16} />}>I’m handling this</MPButton>
        </div>
      )}
      {error && <p className="small text-danger" style={{ marginTop: 6 }} role="alert">{error}</p>}

      <MPCollapsible size="sm" variant="text" style={{ marginTop: 6 }} startIcon={<IconHistory size={16} />}
        title={`History (${alert.history.length})`}>
        <MPTimeline size="sm" active={alert.history.length - 1}>
          {alert.history.map((e, i) => (
            <MPTimelineItem key={`${e.at}-${i}`} title={e.event} meta={new Date(e.at).toLocaleTimeString()}>
              <span className="xs muted">{e.detail}</span>
            </MPTimelineItem>
          ))}
        </MPTimeline>
      </MPCollapsible>
    </MPCard>
  );
}
