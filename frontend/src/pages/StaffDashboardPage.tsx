import {
  IconAlertCircle, IconAlertTriangle, IconBellRinging, IconCheck, IconChecks, IconInbox, IconLoader2, IconPhoneOff, IconPlugConnectedX,
  IconUserCheck, IconUserOff, IconVolume,
} from "@tabler/icons-react";
import { MPAlert, MPCard, MPEmpty, MPSegmentedButton, MPSwitch, useMPSnackbar } from "material-plus-ui";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import type { Alert as AlertT, AlertPriority, Outcome } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import {
  AlertCard, isAssignedTo, isInProgress, MAX_REMINDERS, MIN_CONTACT_ATTEMPTS, OUTCOME_LABEL, TIMEOUT_S, windowText, type Timeouts,
} from "../components/AlertCard";
import { ResponsePanel } from "../components/ResponsePanel";
import { RosterPanel } from "../components/RosterPanel";
import { TelegramConnect } from "../components/TelegramConnect";
import { BellIcon } from "../components/icons";
import { PageHead, scrollBehavior, shortName } from "../components/ui";
import { useDesktopAlerts } from "../hooks/useDesktopAlerts";
import { isOpen, POLL_MS, useLiveAlerts } from "../hooks/useLiveAlerts";
import { usePageMeta } from "../hooks/usePageMeta";
import { humanize, PRIORITY_LEVEL } from "../theme/theme";

type Filter = "open" | "progress" | "mine" | "all";

const CONNECTION = {
  connecting: { label: "Connecting…", tone: "wait" },
  open: { label: "Live", tone: "ok" },
  reconnecting: { label: "Reconnecting…", tone: "wait" },
  closed: { label: "Offline", tone: "down" },
} as const;

/** The queue is worked top-down: every critical alert before any high one, oldest first within a lane. */
const LANES: { priority: AlertPriority; title: string; todo: string; icon: typeof IconInbox }[] = [
  { priority: "CRITICAL", title: "Critical", todo: "Act now. The booking was stopped and the patient told to call an ambulance.",
    icon: IconAlertTriangle },
  { priority: "HIGH", title: "High", todo: "Call the patient back. The booking is paused until someone does.", icon: IconBellRinging },
  { priority: "NORMAL", title: "Normal", todo: "Review soon: same-day requests, and requests held for a nurse's review.", icon: IconInbox },
];

const VIEW_HINT: Record<Filter, string> = {
  open: "Not yet acknowledged, most urgent first. Work from #1 down.",
  progress: "Requests you are handling. Log unanswered calls, and record the outcome to close each one.",
  mine: "Waiting alerts sent to you.",
  all: "Everything, including handled alerts.",
};

export function StaffDashboardPage() {
  const { user } = useAuth();
  const snackbar = useMPSnackbar();
  const { alerts, staff, roster, connection, error, fresh, loaded, upsertAlert, upsertStaff } = useLiveAlerts();
  const [filter, setFilter] = useState<Filter>("open");
  // The card an action just moved: highlighted for a moment so the eye can follow it to its new view.
  const [spotlight, setSpotlight] = useState<string | null>(null);
  const announced = useRef<Set<string>>(new Set());
  // The server's real acknowledgement windows (a demo runs shorter ones); the defaults until it answers.
  const [timeouts, setTimeouts] = useState<Timeouts>(TIMEOUT_S);
  const [maxReminders, setMaxReminders] = useState(MAX_REMINDERS);
  const [minAttempts, setMinAttempts] = useState(MIN_CONTACT_ATTEMPTS);
  const notify = useDesktopAlerts();

  useEffect(() => {
    let live = true;
    api.alertPolicy().then((p) => {
      if (!live) return;
      setTimeouts({ ...TIMEOUT_S, ...p.ack_timeouts });
      setMaxReminders(p.max_reminders);
      if (p.min_contact_attempts) setMinAttempts(p.min_contact_attempts);
    }).catch(() => { /* older server: keep the defaults */ });
    return () => { live = false; };
  }, []);

  const open = useMemo(() => alerts.filter(isOpen), [alerts]);
  const mine = open.filter((a) => isAssignedTo(a, user?.staff_id));
  const count = (p: AlertPriority) => open.filter((a) => a.priority === p).length;
  const unassigned = open.filter((a) => a.status === "UNASSIGNED").length;
  // Taken but not closed: each stays with the clinician who took it until they record the outcome.
  const inProgress = alerts.filter((a) => isInProgress(a) && a.acknowledged_by === user?.staff_id);
  // Changes whenever any alert changes, so the response-time figures follow the queue.
  const version = alerts.map((a) => `${a.alert_id}:${a.status}:${a.contact_attempts ?? 0}`).join("|");
  const shown = { open, progress: inProgress, mine, all: alerts }[filter];
  const me = roster.find((m) => m.staff_id === user?.staff_id);
  // Queue numbers follow the waiting queue's order (alerts arrive sorted: priority, then oldest first).
  const position = useMemo(() => new Map(open.map((a, i) => [a.alert_id, i + 1])), [open]);

  // The waiting count in the tab title, so a background tab still shows the queue.
  usePageMeta(`${open.length ? `(${open.length}) ` : ""}Alert queue · Shtap`);

  useEffect(() => {
    for (const id of fresh) {
      const a = alerts.find((x) => x.alert_id === id);
      if (!a || announced.current.has(id) || a.priority === "NORMAL") continue;
      announced.current.add(id);
      // "P1 · ACS pathway", not the raw title "P1 EMERGENCY · ACS_PATHWAY".
      const headline = a.title.startsWith("Nurse review") ? a.title : [`P${a.triage_level}`, ...a.flags.map(humanize)].join(" · ");
      snackbar.add({ message: <><b>{a.priority} alert</b> · {headline}</>, color: a.priority === "CRITICAL" ? "error" : "tertiary",
        icon: <IconBellRinging size={18} />, priority: "high", timeout: 8000 });
      notify.announce(a);   // sound, and a system notification when this tab is in the background
    }
  }, [fresh, alerts, snackbar, notify]);

  /**
   * Takes the reader to one card: switches to the view that holds it, scrolls it to the middle of the screen,
   * highlights it for a moment and moves keyboard focus to it (the button that was pressed is gone by then).
   */
  const showAlert = (id: string, view: Filter) => {
    setFilter(view);
    setSpotlight(id);
    window.setTimeout(() => {
      const el = document.getElementById(`alert-${id}`);
      el?.scrollIntoView({ behavior: scrollBehavior(), block: "center" });
      el?.focus({ preventScroll: true });
    }, 60);
    window.setTimeout(() => setSpotlight((s) => (s === id ? null : s)), 2600);
  };

  const patientOf = (a: AlertT) => a.details.contact_name ?? "the request";
  /** Every action answers with a short message; a failure also stays on the card, next to the button. */
  const failed = (e: unknown, what: string) => {
    snackbar.add({ message: <><b>{what} failed.</b> {e instanceof Error ? e.message : String(e)}</>, color: "error",
      icon: <IconAlertCircle size={18} />, priority: "high", timeout: 8000 });
    throw e;
  };

  const acknowledge = async (alert: AlertT, note: string) => {
    const taken = await api.acknowledge(alert.alert_id, note.trim() || undefined).catch((e: unknown) => failed(e, "Taking the request"));
    upsertAlert(taken);
    // Acknowledging is idempotent: if another clinician got there first, the server answers with their name.
    if (taken.acknowledged_by && taken.acknowledged_by !== user?.staff_id) {
      const by = shortName(staff.get(taken.acknowledged_by)?.name ?? taken.acknowledged_by);
      snackbar.add({ id: `alert-${alert.alert_id}`, icon: <IconUserCheck size={18} />, timeout: 8000,
        message: <>Already taken by <b>{by}</b>. Nothing to do for <b>{patientOf(alert)}</b>: it stays under <b>All</b>.</> });
      return;
    }
    showAlert(alert.alert_id, "progress");
    const phone = alert.details.contact_phone;
    snackbar.add({ id: `alert-${alert.alert_id}`, icon: <IconCheck size={18} />, timeout: 7000,
      message: <>You’re handling <b>{patientOf(alert)}</b>. It’s now under <b>In progress</b>.{" "}
        {phone ? <>Call {phone}, then record the outcome.</> : <>Record the outcome when you’re done.</>}</> });
  };
  const recordAttempt = async (alert: AlertT, note: string) => {
    let calls = 0;
    try {
      const updated = await api.recordAttempt(alert.alert_id, note.trim() || undefined);
      upsertAlert(updated);
      calls = updated.contact_attempts ?? 0;
    } catch (e) { failed(e, "Logging the call"); }
    snackbar.add({ id: `alert-${alert.alert_id}`, icon: <IconPhoneOff size={18} />, timeout: 6000,
      message: calls >= minAttempts
        ? <>Unanswered call {calls} logged. You can now close it as <b>Could not reach the patient</b>.</>
        : <>Unanswered call {calls} of {minAttempts} logged. Try again in a few minutes.</> });
  };
  const resolve = async (alert: AlertT, outcome: Outcome, note: string, safetyNet: boolean) => {
    try {
      upsertAlert(await api.resolve(alert.alert_id, outcome, note.trim() || undefined, safetyNet));
    } catch (e) { failed(e, "Closing the request"); }
    // The last one closed: back to the waiting queue, where the next request is.
    const left = inProgress.filter((a) => a.alert_id !== alert.alert_id).length;
    if (left === 0 && filter === "progress") setFilter("open");
    snackbar.add({ id: `alert-${alert.alert_id}`, icon: <IconChecks size={18} />, timeout: 8000,
      message: <>Closed: <b>{patientOf(alert)}</b> · {OUTCOME_LABEL[outcome]}.{left === 0 && filter === "progress" ? " Back to the waiting queue." : ""}</>,
      actionLabel: "View", onAction: () => showAlert(alert.alert_id, "all") });
  };

  /** Summary tiles jump to their lane in the waiting queue. */
  const jumpTo = (p: AlertPriority) => {
    setFilter("open");
    window.setTimeout(() => document.getElementById(`lane-${p}`)?.scrollIntoView({ behavior: scrollBehavior(), block: "start" }), 50);
  };

  if (!user) return null;
  const conn = CONNECTION[connection];
  const card = (a: AlertT, queued: boolean) => (
    <AlertCard key={a.alert_id} alert={a} staff={staff} canAcknowledge={Boolean(user.staff_id)} position={queued ? position.get(a.alert_id) : undefined}
      isMine={isAssignedTo(a, user.staff_id)} fresh={fresh.has(a.alert_id)} spotlight={spotlight === a.alert_id} timeouts={timeouts} minAttempts={minAttempts}
      onAcknowledge={acknowledge} onAttempt={recordAttempt} onResolve={resolve} />
  );
  const laned = filter === "open" || filter === "mine";

  return (
    <div className="grid-dash">
      <div className="stack" style={{ ["--gap" as string]: "16px" }}>
        <PageHead title="Alert queue"
          subtitle="Patients whose booking Shtap stopped or paused because their symptoms look urgent. The most urgent are at the top."
          action={<span className={`status-pill${connection === "open" ? "" : " pulse"}`} data-tone={conn.tone} role="status" aria-live="polite">
            <span className="dot" aria-hidden />{conn.label}</span>} />

        <section className="q-summary" aria-label="Open alerts by priority">
          {LANES.map((l) => (
            <button key={l.priority} type="button" className="q-sum" data-level={PRIORITY_LEVEL[l.priority]} data-empty={count(l.priority) === 0}
              onClick={() => jumpTo(l.priority)} aria-label={`${count(l.priority)} ${l.title.toLowerCase()} waiting: show`}>
              <span className="q-sum-icon"><l.icon size={18} aria-hidden /></span>
              <span className="q-sum-count">{count(l.priority)}</span>
              <span className="q-sum-label">{l.title}</span>
            </button>
          ))}
          <div className="q-sum" data-tone={unassigned ? "bad" : undefined} data-empty={unassigned === 0}>
            <span className="q-sum-icon"><IconUserOff size={18} aria-hidden /></span>
            <span className="q-sum-count">{unassigned}</span>
            <span className="q-sum-label">Unassigned</span>
          </div>
        </section>

        {error && <MPAlert color="error" variant="tonal" role="alert">{error}</MPAlert>}
        {(connection === "reconnecting" || connection === "closed") && (
          <MPAlert variant="outlined" icon={<IconPlugConnectedX size={20} />} data-testid="not-live"
            title="Live updates are not connected">
            Until the connection is back, the queue refreshes every {POLL_MS / 1000} seconds, so a new alert can arrive late.
            Shtap keeps trying to reconnect.
          </MPAlert>
        )}
        {unassigned > 0 && (
          <MPAlert color="error" variant="tonal" role="alert" icon={<IconUserOff size={20} />} data-testid="duty-banner"
            title={roster.some((s) => s.on_duty) ? "No eligible clinician is on duty" : "No clinician is on duty"}>
            {unassigned === 1 ? "1 alert is" : `${unassigned} alerts are`} waiting and will be delivered as soon as someone
            starts a shift in “Who gets alerts”.
          </MPAlert>
        )}
        {!user.staff_id && <MPAlert variant="outlined">Signed in as administrator: only rostered clinicians can acknowledge alerts.</MPAlert>}
        <div className="notify-row" data-testid="notify-row">
          <span className="xs semibold">Notify me on this device</span>
          <MPSwitch size="sm" checked={notify.sound} onCheckedChange={notify.enableSound}
            label={<span className="switch-label"><IconVolume size={17} aria-hidden />Sound</span>} data-testid="notify-sound" />
          {notify.sound && !notify.audible && (
            <span className="xs muted" data-testid="sound-locked">Muted by the browser until you click or press a key on this page.</span>
          )}
          <MPSwitch size="sm" checked={notify.desktop} onCheckedChange={(on) => void notify.enableDesktop(on)}
            disabled={!notify.supported || notify.permission === "denied"}
            label={<span className="switch-label"><BellIcon size={16} />Desktop notifications</span>} data-testid="notify-desktop" />
          {notify.permission === "denied" && <span className="xs muted">Blocked in this browser's site settings.</span>}
          <TelegramConnect />
        </div>
        {me && !me.on_duty && (
          <MPAlert variant="outlined" icon={<IconUserOff size={20} />} data-testid="off-shift">
            You are off shift, so no alerts are sent to you. Start your shift in “Who gets alerts”.
          </MPAlert>
        )}

        <div className="stack" style={{ ["--gap" as string]: "6px" }}>
          <MPSegmentedButton aria-label="Filter alerts" className="filter-tabs" value={[filter]} onValueChange={(v) => v[0] && setFilter(v[0] as Filter)}
            items={[{ value: "open", label: `Waiting (${open.length})` }, { value: "progress", label: `In progress (${inProgress.length})` },
              { value: "mine", label: `Mine (${mine.length})` }, { value: "all", label: `All (${alerts.length})` }]} />
          <p className="xs muted">{VIEW_HINT[filter]}</p>
        </div>

        {!loaded ? (
          <MPCard>
            <MPEmpty icon={<IconLoader2 size={30} className="f-spin" aria-hidden />} title="Loading the queue…" data-testid="queue-loading">
              <p className="small muted center" role="status" style={{ maxWidth: 420, margin: "0 auto" }}>
                {error ? "The alerts could not be loaded yet. Shtap tries again by itself." : "Fetching the alerts waiting for a clinician."}
              </p>
            </MPEmpty>
          </MPCard>
        ) : alerts.length === 0 || (shown.length === 0 && !laned) ? (
          <MPCard>
            <MPEmpty icon={<IconInbox size={30} aria-hidden />} title={alerts.length === 0 ? "No alerts yet" : "Nothing in progress"}>
              <p className="small muted center" style={{ maxWidth: 420, margin: "0 auto" }}>
                {alerts.length > 0
                  ? "Requests you take stay here until you record how they ended."
                  : connection === "open"
                    ? "Open the Symptom checker in another tab and click Request appointment with an urgent example such as “Possible stroke”. The alert appears here instantly."
                    : "Open the Symptom checker in another tab and click Request appointment with an urgent example such as “Possible stroke”. While live updates are down, it appears at the next refresh."}
              </p>
            </MPEmpty>
          </MPCard>
        ) : laned ? (
          LANES.map((l) => {
            const items = shown.filter((a) => a.priority === l.priority);
            return (
              <section key={l.priority} id={`lane-${l.priority}`} className="lane" data-level={PRIORITY_LEVEL[l.priority]}
                data-empty={items.length === 0} aria-labelledby={`lane-${l.priority}-title`}>
                <header className="lane-head">
                  <span className="lane-icon"><l.icon size={18} aria-hidden /></span>
                  <div style={{ minWidth: 0 }}>
                    <h2 id={`lane-${l.priority}-title`} className="lane-title">
                      {l.title} <span className="lane-count">{items.length}</span>
                    </h2>
                    <p className="xs" data-testid={`lane-${l.priority}-window`}>{l.todo} Acknowledge within {windowText(timeouts[l.priority])}.</p>
                  </div>
                </header>
                {items.length === 0
                  ? <p className="lane-empty xs muted">Nothing waiting.</p>
                  : <div className="stack" style={{ ["--gap" as string]: "12px" }}>{items.map((a) => card(a, true))}</div>}
              </section>
            );
          })
        ) : shown.map((a) => card(a, false))}
      </div>
      <div className="s-sticky">
        <div className="stack" style={{ ["--gap" as string]: "16px" }}>
          <RosterPanel roster={roster} user={user} onChange={upsertStaff} timeouts={timeouts} maxReminders={maxReminders} />
          <ResponsePanel version={version} />
        </div>
      </div>
    </div>
  );
}
