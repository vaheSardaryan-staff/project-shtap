import { IconAlertTriangle, IconBellRinging, IconInbox, IconUserOff } from "@tabler/icons-react";
import { MPAlert, MPCard, MPEmpty, MPSegmentedButton, useMPSnackbar } from "material-plus-ui";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import type { Alert as AlertT, AlertPriority } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { AlertCard, isAssignedTo, isInProgress, MAX_REMINDERS, TIMEOUT_S, windowText, type Timeouts } from "../components/AlertCard";
import { RosterPanel } from "../components/RosterPanel";
import { PageHead } from "../components/ui";
import { useLiveAlerts } from "../hooks/useLiveAlerts";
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
  progress: "Call-backs and reviews you acknowledged. Shtap does not record their outcome, so they stay here.",
  mine: "Waiting alerts sent to you.",
  all: "Everything, including handled alerts.",
};

export function StaffDashboardPage() {
  const { user } = useAuth();
  const snackbar = useMPSnackbar();
  const { alerts, staff, roster, connection, error, fresh, upsertAlert, upsertStaff } = useLiveAlerts();
  const [filter, setFilter] = useState<Filter>("open");
  const announced = useRef<Set<string>>(new Set());
  // The server's real acknowledgement windows (a demo runs shorter ones); the defaults until it answers.
  const [timeouts, setTimeouts] = useState<Timeouts>(TIMEOUT_S);
  const [maxReminders, setMaxReminders] = useState(MAX_REMINDERS);

  useEffect(() => {
    let live = true;
    api.alertPolicy().then((p) => {
      if (!live) return;
      setTimeouts({ ...TIMEOUT_S, ...p.ack_timeouts });
      setMaxReminders(p.max_reminders);
    }).catch(() => { /* older server: keep the defaults */ });
    return () => { live = false; };
  }, []);

  const open = useMemo(() => alerts.filter((a) => a.status !== "ACKNOWLEDGED"), [alerts]);
  const mine = open.filter((a) => isAssignedTo(a, user?.staff_id));
  const count = (p: AlertPriority) => open.filter((a) => a.priority === p).length;
  const unassigned = open.filter((a) => a.status === "UNASSIGNED").length;
  // Acknowledged call-backs and reviews stay with the person who took them: Shtap does not record their outcome yet.
  const inProgress = alerts.filter((a) => isInProgress(a) && a.acknowledged_by === user?.staff_id);
  const shown = { open, progress: inProgress, mine, all: alerts }[filter];
  const me = roster.find((m) => m.staff_id === user?.staff_id);
  // Queue numbers follow the waiting queue's order (alerts arrive sorted: priority, then oldest first).
  const position = useMemo(() => new Map(open.map((a, i) => [a.alert_id, i + 1])), [open]);

  useEffect(() => {
    const base = "Shtap";
    document.title = open.length ? `(${open.length}) ${base}` : base;
    return () => { document.title = base; };
  }, [open.length]);

  useEffect(() => {
    for (const id of fresh) {
      const a = alerts.find((x) => x.alert_id === id);
      if (!a || announced.current.has(id) || a.priority === "NORMAL") continue;
      announced.current.add(id);
      // "P1 · ACS pathway", not the raw title "P1 EMERGENCY · ACS_PATHWAY".
      const headline = a.title.startsWith("Nurse review") ? a.title : [`P${a.triage_level}`, ...a.flags.map(humanize)].join(" · ");
      snackbar.add({ message: <><b>{a.priority} alert</b> · {headline}</>, color: a.priority === "CRITICAL" ? "error" : "tertiary",
        icon: <IconBellRinging size={18} />, priority: "high", timeout: 8000 });
    }
  }, [fresh, alerts, snackbar]);

  const acknowledge = async (alert: AlertT, note: string) => {
    upsertAlert(await api.acknowledge(alert.alert_id, note.trim() || undefined));
  };

  /** Summary tiles jump to their lane in the waiting queue. */
  const jumpTo = (p: AlertPriority) => {
    setFilter("open");
    window.setTimeout(() => document.getElementById(`lane-${p}`)?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
  };

  if (!user) return null;
  const conn = CONNECTION[connection];
  const card = (a: AlertT, queued: boolean) => (
    <AlertCard key={a.alert_id} alert={a} staff={staff} canAcknowledge={Boolean(user.staff_id)} position={queued ? position.get(a.alert_id) : undefined}
      isMine={isAssignedTo(a, user.staff_id)} fresh={fresh.has(a.alert_id)} timeouts={timeouts} onAcknowledge={acknowledge} />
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
        {unassigned > 0 && (
          <MPAlert color="error" variant="tonal" role="alert" icon={<IconUserOff size={20} />} data-testid="duty-banner"
            title={roster.some((s) => s.on_duty) ? "No eligible clinician is on duty" : "No clinician is on duty"}>
            {unassigned === 1 ? "1 alert is" : `${unassigned} alerts are`} waiting and will be delivered as soon as someone
            starts a shift in “Who gets alerts”.
          </MPAlert>
        )}
        {!user.staff_id && <MPAlert variant="outlined">Signed in as administrator: only rostered clinicians can acknowledge alerts.</MPAlert>}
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

        {alerts.length === 0 || (shown.length === 0 && !laned) ? (
          <MPCard>
            <MPEmpty icon={<IconInbox size={30} aria-hidden />} title={alerts.length === 0 ? "No alerts yet" : "Nothing in progress"}>
              <p className="small muted center" style={{ maxWidth: 420, margin: "0 auto" }}>
                {alerts.length === 0
                  ? "Open the Symptom checker in another tab and click Request appointment with an urgent example such as “Possible stroke”. The alert appears here instantly."
                  : "Call-backs and nurse reviews you acknowledge stay here, because Shtap does not yet record their outcome."}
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
        <RosterPanel roster={roster} user={user} onChange={upsertStaff} timeouts={timeouts} maxReminders={maxReminders} />
      </div>
    </div>
  );
}
