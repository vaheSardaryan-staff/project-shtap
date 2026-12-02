import { IconAlertTriangle, IconBellRinging, IconInbox, IconUserOff } from "@tabler/icons-react";
import { MPAlert, MPCard, MPEmpty, MPSegmentedButton, useMPSnackbar } from "material-plus-ui";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import type { Alert as AlertT, Level } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { AlertCard, isInProgress } from "../components/AlertCard";
import { RosterPanel } from "../components/RosterPanel";
import { PageHead } from "../components/ui";
import { useLiveAlerts } from "../hooks/useLiveAlerts";

type Filter = "open" | "progress" | "mine" | "all";

const CONNECTION = {
  connecting: { label: "Connecting…", tone: "wait" },
  open: { label: "Live", tone: "ok" },
  reconnecting: { label: "Reconnecting…", tone: "wait" },
  closed: { label: "Offline", tone: "down" },
} as const;

function Kpi({ value, label, level, icon: Icon }: { value: number; label: string; level?: Level; icon: typeof IconInbox }) {
  return (
    <MPCard className="kpi" data-level={level}
      style={level ? { ["--kpi" as string]: "var(--lvl-solid)", ["--kpi-soft" as string]: "var(--lvl-soft)", ["--kpi-ink" as string]: "var(--lvl-ink)" } : undefined}>
      <div className="row nowrap between">
        <div>
          <div className="kpi-value">{value}</div>
          <div className="eyebrow" style={{ marginTop: 4 }}>{label}</div>
        </div>
        <span className="kpi-icon"><Icon size={22} aria-hidden /></span>
      </div>
    </MPCard>
  );
}

export function StaffDashboardPage() {
  const { user } = useAuth();
  const snackbar = useMPSnackbar();
  const { alerts, staff, roster, connection, error, fresh, upsertAlert, upsertStaff } = useLiveAlerts();
  const [filter, setFilter] = useState<Filter>("open");
  const announced = useRef<Set<string>>(new Set());

  const open = useMemo(() => alerts.filter((a) => a.status !== "ACKNOWLEDGED"), [alerts]);
  const mine = open.filter((a) => a.assigned_to && a.assigned_to === user?.staff_id);
  const count = (p: string) => open.filter((a) => a.priority === p).length;
  const unassigned = open.filter((a) => a.status === "UNASSIGNED").length;
  // Acknowledged call-backs and reviews stay with the person who took them: Shtap does not record their outcome yet.
  const inProgress = alerts.filter((a) => isInProgress(a) && a.acknowledged_by === user?.staff_id);
  const shown = { open, progress: inProgress, mine, all: alerts }[filter];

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
      snackbar.add({ message: <><b>{a.priority} alert</b> · {a.title}</>, color: a.priority === "CRITICAL" ? "error" : "tertiary",
        icon: <IconBellRinging size={18} />, priority: "high", timeout: 8000 });
    }
  }, [fresh, alerts, snackbar]);

  const acknowledge = async (alert: AlertT, note: string) => {
    upsertAlert(await api.acknowledge(alert.alert_id, note.trim() || undefined));
  };

  if (!user) return null;
  const conn = CONNECTION[connection];
  return (
    <div className="grid-dash">
      <div className="stack" style={{ ["--gap" as string]: "16px" }}>
        <PageHead title="Staff alerts"
          subtitle="Urgent appointment requests are intercepted and routed here. Unacknowledged alerts escalate up the on-call chain."
          action={<span className={`status-pill${connection === "open" ? "" : " pulse"}`} data-tone={conn.tone} role="status" aria-live="polite">
            <span className="dot" aria-hidden />{conn.label}</span>} />

        <section className="grid-kpi" aria-label="Open alerts by priority">
          <Kpi value={count("CRITICAL")} label="Critical" level={1} icon={IconAlertTriangle} />
          <Kpi value={count("HIGH")} label="High" level={2} icon={IconBellRinging} />
          <Kpi value={count("NORMAL")} label="Normal" level={3} icon={IconInbox} />
          <Kpi value={unassigned} label="Unassigned" level={unassigned ? 1 : undefined} icon={IconUserOff} />
        </section>

        <MPSegmentedButton aria-label="Filter alerts" value={[filter]} onValueChange={(v) => v[0] && setFilter(v[0] as Filter)}
          items={[{ value: "open", label: `Waiting (${open.length})` }, { value: "progress", label: `In progress (${inProgress.length})` },
            { value: "mine", label: `Mine (${mine.length})` }, { value: "all", label: `All (${alerts.length})` }]} />

        {error && <MPAlert color="error" variant="tonal" role="alert">{error}</MPAlert>}
        {unassigned > 0 && (
          <MPAlert color="error" variant="tonal" role="alert" icon={<IconUserOff size={20} />} data-testid="duty-banner"
            title={roster.some((s) => s.on_duty) ? "No eligible clinician is on duty" : "No clinician is on duty"}>
            {unassigned === 1 ? "1 alert is" : `${unassigned} alerts are`} waiting and will be delivered as soon as someone
            starts a shift in the roster.
          </MPAlert>
        )}
        {!user.staff_id && <MPAlert variant="outlined">Signed in as administrator: only rostered clinicians can acknowledge alerts.</MPAlert>}

        {shown.length === 0 ? (
          <MPCard>
            <MPEmpty icon={<IconInbox size={30} aria-hidden />}
              title={alerts.length === 0 ? "No alerts yet" : filter === "progress" ? "Nothing in progress" : "Nothing waiting here"}>
              <p className="small muted center" style={{ maxWidth: 420, margin: "0 auto" }}>
                {alerts.length === 0
                  ? "Open the Symptom checker in another tab and click Request appointment with an urgent example such as “Possible stroke”. The alert appears here instantly."
                  : filter === "progress"
                    ? "Call-backs and nurse reviews you acknowledge stay here, because Shtap does not yet record their outcome."
                    : "All alerts in this view have been acknowledged."}
              </p>
            </MPEmpty>
          </MPCard>
        ) : shown.map((a) => (
          <AlertCard key={a.alert_id} alert={a} staff={staff} canAcknowledge={Boolean(user.staff_id)}
            isMine={a.assigned_to === user.staff_id} fresh={fresh.has(a.alert_id)} onAcknowledge={acknowledge} />
        ))}
      </div>
      <div className="s-sticky">
        <RosterPanel roster={roster} user={user} onChange={upsertStaff} />
      </div>
    </div>
  );
}
