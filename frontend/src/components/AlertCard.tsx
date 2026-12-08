import { IconAlertTriangle, IconArrowUp, IconCheck, IconClock, IconNote, IconPhone, IconUserCheck, IconUserOff } from "@tabler/icons-react";
import { MPButton, MPCard, MPCollapsible, MPTextField, MPTimeline, MPTimelineItem, MPTooltip } from "material-plus-ui";
import { useEffect, useState } from "react";
import type { Alert, AlertPriority, BookingStatus, StaffMember } from "../api/types";
import { formatAge } from "../i18n/age";
import { CONFLICT_TEXT } from "../i18n/patient";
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

/**
 * Seconds to acknowledge before an alert moves up the chain: the server's defaults, used until
 * `GET /alerts/policy` answers (it reports the configured values, e.g. 20 s in a demo).
 */
export const TIMEOUT_S: Timeouts = { CRITICAL: 60, HIGH: 300, NORMAL: 1800 };
export type Timeouts = Record<AlertPriority, number>;
/** At the top of the chain the last responder is re-paged this often, then the alert just stays overdue. */
export const MAX_REMINDERS = 3;

/** "20 seconds", "1 minute", "30 minutes": an acknowledgement window in words. */
export function windowText(seconds: number): string {
  const s = Math.round(seconds);
  if (s === 60) return "1 minute";
  if (s < 120) return s === 1 ? "1 second" : `${s} seconds`;
  return `${Math.round(s / 60)} minutes`;
}

/** "20 s", "1 min", "30 min": the same window on a chip. */
export function windowChip(seconds: number): string {
  const s = Math.round(seconds);
  return s < 120 && s !== 60 ? `${s} s` : `${Math.round(s / 60)} min`;
}

/**
 * Length of the current acknowledgement window, from the latest dispatch / escalation / reminder to the
 * deadline. Read from the alert itself, so the ring stays right when the server runs other timeouts
 * (e.g. the 20 s demo setting); falls back to the defaults when the history does not say.
 */
export function ackWindowSeconds(alert: Pick<Alert, "priority" | "ack_deadline" | "history">, timeouts: Timeouts = TIMEOUT_S): number {
  const fallback = timeouts[alert.priority];
  if (!alert.ack_deadline || alert.history.length === 0) return fallback;
  const start = Math.max(...alert.history.map((e) => new Date(e.at).getTime()));
  const seconds = (new Date(alert.ack_deadline).getTime() - start) / 1000;
  return seconds > 0 ? seconds : fallback;
}

/** "4 min", "1 h 12 min": how long the patient has been waiting. */
export function waitedFor(iso: string, now: number): string {
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
}

/** What happened to the patient's booking. Older alerts lack `booking_status`, so infer it from the alert. */
export function bookingStatusOf(alert: Alert): BookingStatus {
  if (alert.details.booking_status) return alert.details.booking_status;
  if (alert.title.startsWith("Nurse review")) return "PENDING_NURSE_REVIEW";
  return alert.priority === "CRITICAL" ? "INTERCEPTED_EMERGENCY" : alert.priority === "HIGH" ? "INTERCEPTED_CALLBACK" : "FAST_TRACKED";
}

/** Sent to this staff member. An unassigned alert belongs to nobody, including an admin without a staff record. */
export function isAssignedTo(alert: Pick<Alert, "assigned_to">, staffId: string | null | undefined): boolean {
  return Boolean(alert.assigned_to) && alert.assigned_to === staffId;
}

/** Acknowledged, but the patient's request is still unresolved (a call-back or a review). */
export function isInProgress(alert: Alert): boolean {
  return alert.status === "ACKNOWLEDGED" && bookingStatusOf(alert) in STILL_OPEN;
}

/** Requests that stay open after acknowledgement: Shtap does not record the call-back or the review outcome. */
const STILL_OPEN: Partial<Record<BookingStatus, string>> = {
  INTERCEPTED_CALLBACK: "Patient request still open: Shtap does not record whether the patient was reached.",
  PENDING_NURSE_REVIEW: "Patient request still open: the booking stays on hold until the review is done.",
};

/** What the clinician has to do, in a few words. The full sentence is under "Details". */
const TODO: Record<BookingStatus, string> = {
  INTERCEPTED_EMERGENCY: "Emergency · told to call an ambulance",
  INTERCEPTED_CALLBACK: "Call the patient back",
  PENDING_NURSE_REVIEW: "Review the request",
  FAST_TRACKED: "Same-day appointment requested",
  CONFIRMED: "Appointment requested",
};

const BOOKING: Record<BookingStatus, string> = {
  INTERCEPTED_EMERGENCY: "Booking stopped. The patient was told to call an ambulance.",
  INTERCEPTED_CALLBACK: "Booking paused until someone contacts the patient.",
  PENDING_NURSE_REVIEW: "Booking on hold until reviewed. No appointment was scheduled.",
  FAST_TRACKED: "Same-day appointment request recorded (a suggested time, not a calendar booking).",
  CONFIRMED: "Appointment request recorded.",
};

/** Time left to acknowledge as a ring, with the label centred in it (drawn here so the centring is exact). */
function DeadlineRing({ fraction, label, overdue, tip }: { fraction: number; label: string; overdue: boolean; tip: string }) {
  const r = 19;
  const c = 2 * Math.PI * r;
  return (
    <MPTooltip content={tip}>
      <span className="dl-ring" data-overdue={overdue} tabIndex={0} role="img" aria-label={`Time left to acknowledge: ${tip}`}>
        <svg viewBox="0 0 48 48" width="48" height="48" aria-hidden>
          <circle className="dl-ring-track" cx="24" cy="24" r={r} />
          <circle className="dl-ring-bar" cx="24" cy="24" r={r} strokeDasharray={c}
            strokeDashoffset={c * (1 - Math.min(1, Math.max(0, fraction)))} transform="rotate(-90 24 24)" />
        </svg>
        <span className="dl-ring-text" aria-hidden>{label}</span>
      </span>
    </MPTooltip>
  );
}

interface Props {
  alert: Alert;
  staff: Map<string, StaffMember>;
  canAcknowledge: boolean;
  isMine: boolean;
  fresh: boolean;
  /** Place in the queue (1 = handle first); absent outside the waiting queue. */
  position?: number;
  /** The server's acknowledgement windows, for alerts whose history does not give theirs. */
  timeouts?: Timeouts;
  onAcknowledge: (alert: Alert, note: string) => Promise<void>;
}

/** "Dr. L. Sargsyan (Senior on-call)" → "Dr. L. Sargsyan": the role is on the roster already. */
const short = (name: string) => name.replace(/ \(.*\)/, "");

export function AlertCard({ alert, staff, canAcknowledge, isMine, fresh, position, timeouts, onAcknowledge }: Props) {
  const now = useNow(1000);
  const [note, setNote] = useState("");
  const [noteOpen, setNoteOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const name = (id: string | null) => (id ? short(staff.get(id)?.name ?? id) : "—");
  const done = alert.status === "ACKNOWLEDGED";
  const reminders = alert.history.filter((e) => e.event === "reminded").length;
  const remaining = alert.ack_deadline ? Math.max(0, (new Date(alert.ack_deadline).getTime() - now) / 1000) : 0;
  const overdue = !done && alert.ack_deadline !== null && remaining <= 0;
  // Past the last reminder nothing more happens automatically: say so instead of "moving up now".
  const stuck = overdue && reminders >= MAX_REMINDERS;
  const d = alert.details;
  const bookingStatus = bookingStatusOf(alert);
  const todo = bookingStatus === "INTERCEPTED_CALLBACK" && !d.contact_phone ? `${TODO[bookingStatus]} · no phone given` : TODO[bookingStatus];
  const language = d.language ? `${d.language.toUpperCase()}${d.romanized ? " (Latin letters)" : ""}` : null;

  const status = {
    QUEUED: "Sending…",
    DISPATCHED: `Sent to ${name(alert.assigned_to)}`,
    ESCALATED: `Moved up to ${name(alert.assigned_to)}`,
    UNASSIGNED: "Nobody on duty: not delivered yet",
    ACKNOWLEDGED: `Acknowledged by ${name(alert.acknowledged_by)}`,
  }[alert.status];
  const StatusIcon = { QUEUED: IconClock, DISPATCHED: IconUserCheck, ESCALATED: IconArrowUp, UNASSIGNED: IconUserOff, ACKNOWLEDGED: IconCheck }[alert.status];
  const ackNote = done ? [...alert.history].reverse().find((e) => e.event === "acknowledged")?.detail.split(": ").slice(1).join(": ") : "";
  const ring = alert.ack_deadline && !done ? {
    label: overdue ? "late" : remaining < 120 ? `${Math.round(remaining)}s` : `${Math.ceil(remaining / 60)}m`,
    tip: overdue ? (stuck ? "overdue: nobody has acknowledged" : "moving up now") : deadlineText(alert.ack_deadline, now).text,
  } : null;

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
      data-overdue={overdue} render={<article aria-label={`${position ? `#${position} ` : ""}${alert.priority} alert ${alert.title}`} />}>
      <div className="ac-top">
        {position !== undefined && <span className="q-pos" aria-hidden>{position}</span>}
        <div className="ac-main">
          <div className="ac-name-row">
            <h3 className="ac-name">{d.contact_name ?? "Unnamed patient"}</h3>
            {d.age_years != null && <span className="ac-age">{formatAge(d.age_years, "en", "short")}</span>}
            {d.pregnant && <Tag small>pregnant</Tag>}
            {d.postpartum && <Tag small>postpartum</Tag>}
            {isMine && !done && <Tag tone="brand" small>assigned to you</Tag>}
          </div>
          <p className="ac-meta">
            {position === undefined && <><PriorityBadge priority={alert.priority} />{" "}</>}
            <span className="ac-todo" data-testid="alert-action">{todo}</span>
            <span className="muted"> · {done ? relativeTime(alert.created_at, now) : `waiting ${waitedFor(alert.created_at, now)}`}</span>
            {language && <span className="muted"> · {language}</span>}
          </p>
        </div>
        {ring && <DeadlineRing fraction={Math.min(1, remaining / ackWindowSeconds(alert, timeouts))} label={ring.label} overdue={overdue} tip={ring.tip} />}
      </div>

      {d.contact_phone && (
        <a className="ac-phone" href={`tel:${d.contact_phone.replace(/[^\d+]/g, "")}`}><IconPhone size={15} aria-hidden />{d.contact_phone}</a>
      )}
      {d.patient_text ? <p className="ac-quote">“{d.patient_text}”</p> : !d.findings && <p className="small muted">{alert.summary}</p>}
      {d.romanized && d.read_as && <p className="xs muted ac-readas">Read as: <span lang={d.language}>{d.read_as}</span></p>}
      {(d.conflicts?.length ?? 0) > 0 && (
        <p className="small ac-conflict" data-testid="alert-conflicts">
          <IconAlertTriangle size={15} aria-hidden /> Details don't fit together:{" "}
          {d.conflicts!.map((c) => CONFLICT_TEXT[c]?.en.replace("{age}", d.age_years != null ? formatAge(d.age_years, "en", "bare") : "") ?? c).join(" ")}
          {" "}Check them with the patient.
        </p>
      )}
      {(d.findings?.length ?? 0) > 0 && (
        <p className="ac-findings">{d.findings!.map((f) => <span key={f.sctid} className="ac-finding">{f.term}</span>)}</p>
      )}

      <div className="ac-foot">
        <p className="ac-status" data-tone={done ? "done" : alert.status === "UNASSIGNED" || stuck ? "bad" : overdue ? "warn" : undefined}>
          <StatusIcon size={15} aria-hidden />
          <span>
            {status}
            {reminders > 0 && !done && <> · reminded {reminders}×</>}
            {stuck && <b> · overdue: nobody has acknowledged</b>}
            {ackNote && <span className="muted"> · “{ackNote}”</span>}
          </span>
        </p>
        {!done && canAcknowledge && (
          <div className="ac-actions">
            {!noteOpen && (
              <MPButton size="sm" variant="text" startIcon={<IconNote size={16} />} onClick={() => setNoteOpen(true)}>Add note</MPButton>
            )}
            <MPButton size="sm" onClick={acknowledge} loading={busy} startIcon={<IconCheck size={16} />}>I’m handling this</MPButton>
          </div>
        )}
      </div>
      {!done && canAcknowledge && noteOpen && (
        <div style={{ marginTop: 8 }}>
          <MPTextField size="sm" aria-label="Note" placeholder="e.g. calling the patient now" value={note} maxLength={500}
            onChange={setNote} onSubmit={() => void acknowledge()} fullWidth autoFocus />
        </div>
      )}
      {done && STILL_OPEN[bookingStatus] && <p className="small text-warning semibold ac-open" data-testid="still-open">{STILL_OPEN[bookingStatus]}</p>}
      {error && <p className="small text-danger" style={{ marginTop: 6 }} role="alert">{error}</p>}

      <MPCollapsible size="sm" variant="text" className="ac-details" title="Details">
        <dl className="ac-dl">
          <dt>Booking</dt><dd>{BOOKING[bookingStatus]}</dd>
          {alert.patient_id && <><dt>Patient ID</dt><dd>{alert.patient_id}</dd></>}
          {(d.findings?.length ?? 0) > 0 && (
            <><dt>SNOMED CT</dt><dd>{d.findings!.map((f) => `${f.term} ${f.sctid}`).join(" · ")}</dd></>
          )}
          {alert.flags.length > 0 && <><dt>Pathways</dt><dd data-testid="alert-pathways">{alert.flags.map(humanize).join(", ")}</dd></>}
          {alert.status === "ESCALATED" && <><dt>Why moved up</dt><dd>Nobody acknowledged in time at the previous step.</dd></>}
        </dl>
        <p className="xs semibold" style={{ margin: "12px 0 4px" }}>History</p>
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
