import { IconArrowDown } from "@tabler/icons-react";
import { MPCard, MPSwitch, MPVisuallyHidden } from "material-plus-ui";
import { useState } from "react";
import { api } from "../api/client";
import type { StaffMember, User } from "../api/types";
import { MAX_REMINDERS, TIMEOUT_S, windowChip, type Timeouts } from "./AlertCard";
import { initials } from "./Layout";
import { shortName, Tag } from "./ui";

/** The on-call chain, one rank per step. An alert climbs it until someone acknowledges. */
const STEP: Record<number, { title: string; note: string }> = {
  1: { title: "Triage nurses", note: "First for High and Normal alerts" },
  2: { title: "Physicians", note: "First for Critical alerts" },
  3: { title: "Senior on-call", note: "Last step" },
};

/** The step already says "nurses" or "physicians", so the name drops the title and the role in brackets. */
const rosterName = (name: string) => shortName(name).replace(/^Triage Nurse /, "");

interface Props {
  roster: StaffMember[];
  user: User;
  onChange: (m: StaffMember) => void;
  /** The server's acknowledgement windows and reminder limit (GET /alerts/policy). */
  timeouts?: Timeouts;
  maxReminders?: number;
}

export function RosterPanel({ roster, user, onChange, timeouts = TIMEOUT_S, maxReminders = MAX_REMINDERS }: Props) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const toggle = async (m: StaffMember) => {
    setBusy(m.staff_id);
    setError(null);
    try {
      onChange(await api.setDuty(m.staff_id, !m.on_duty));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const ranks = [...new Set(roster.map((m) => m.escalation_rank))].sort((a, b) => a - b);
  return (
    <MPCard className="roster" render={<section aria-labelledby="roster-title" />}>
      <h2 id="roster-title" className="roster-title">Who gets alerts</h2>
      <p className="small muted" style={{ marginTop: 4 }}>
        An alert goes to someone <b>on shift</b> at step 1. If nobody presses “I’m handling this” in time, it moves up to the next step.
      </p>

      <ol className="ladder">
        {ranks.map((rank, i) => {
          const step = STEP[rank] ?? { title: `Rank ${rank}`, note: "" };
          const people = roster.filter((m) => m.escalation_rank === rank);
          const onShift = people.filter((m) => m.on_duty).length;
          return (
            <li key={rank} className="ladder-step">
              <div className="ladder-head">
                <span className="ladder-num" aria-hidden>{i + 1}</span>
                <div style={{ minWidth: 0 }}>
                  <h3 className="small semibold">Step {i + 1}: {step.title}
                    <span className="xs muted" style={{ fontWeight: 500 }}> · {onShift} of {people.length} on shift</span></h3>
                  {step.note && <p className="xs muted">{step.note}</p>}
                </div>
              </div>
              <ul className="ladder-people">
                {people.map((m) => {
                  const canEdit = user.role === "admin" || user.staff_id === m.staff_id;
                  const me = user.staff_id === m.staff_id;
                  return (
                    <li key={m.staff_id} className="person" data-on={m.on_duty} data-me={me}>
                      <span className="avatar-initials" data-on={m.on_duty} aria-hidden>{initials(m.name)}</span>
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div className="row nowrap" style={{ ["--gap" as string]: "4px" }}>
                          <span className="small semibold s-truncate">{rosterName(m.name)}</span>
                          {me && <Tag tone="brand" small>you</Tag>}
                        </div>
                        <span className="xs muted">Speaks {m.languages.map((l) => l.toUpperCase()).join(", ")}</span>
                      </div>
                      {canEdit ? (
                        <div className="duty-switch">
                          <span className="xs semibold" aria-hidden>{m.on_duty ? "On shift" : "Off shift"}</span>
                          <MPSwitch checked={m.on_duty} disabled={busy === m.staff_id} onCheckedChange={() => toggle(m)}
                            label={<MPVisuallyHidden>{`${m.on_duty ? "End" : "Start"} shift for ${m.name}`}</MPVisuallyHidden>} />
                        </div>
                      ) : (
                        <span className="duty" data-on={m.on_duty}><span className="duty-dot" aria-hidden />{m.on_duty ? "On shift" : "Off shift"}</span>
                      )}
                    </li>
                  );
                })}
              </ul>
              {i < ranks.length - 1 && (
                <p className="ladder-arrow xs muted"><IconArrowDown size={14} aria-hidden />no answer in time</p>
              )}
            </li>
          );
        })}
      </ol>

      <div className="ladder-times">
        <p className="xs semibold">Time to acknowledge before it moves up</p>
        <div className="row" style={{ ["--gap" as string]: "6px", marginTop: 6 }} data-testid="ack-windows">
          <span className="time-chip" data-level={1}>Critical {windowChip(timeouts.CRITICAL)}</span>
          <span className="time-chip" data-level={2}>High {windowChip(timeouts.HIGH)}</span>
          <span className="time-chip" data-level={3}>Normal {windowChip(timeouts.NORMAL)}</span>
        </div>
      </div>
      <ul className="ladder-notes xs muted">
        <li>Critical alerts skip the nurses, unless no physician is on shift.</li>
        <li>At the last step the alert is re-sent up to {maxReminders} times, then stays overdue at the top of the queue.</li>
        <li>Nobody on shift? Alerts wait as <b>Unassigned</b> and go out as soon as someone starts a shift.</li>
      </ul>
      {error && <p className="small text-danger" style={{ marginTop: 8 }} role="alert">{error}</p>}
    </MPCard>
  );
}
