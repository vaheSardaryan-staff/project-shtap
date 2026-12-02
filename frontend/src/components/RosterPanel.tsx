import { MPCard, MPSwitch, MPVisuallyHidden } from "material-plus-ui";
import { useState } from "react";
import { api } from "../api/client";
import type { StaffMember, User } from "../api/types";
import { initials } from "./Layout";
import { Tag } from "./ui";

const RANK_LABEL: Record<number, string> = { 1: "First response · nurses", 2: "Physicians", 3: "Senior on-call" };

export function RosterPanel({ roster, user, onChange }: { roster: StaffMember[]; user: User; onChange: (m: StaffMember) => void }) {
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

  const ranks = [...new Set(roster.map((m) => m.escalation_rank))];
  return (
    <MPCard render={<section aria-labelledby="roster-title" />}>
      <h2 id="roster-title" style={{ fontSize: 16 }}>On-duty roster</h2>
      <p className="xs muted" style={{ margin: "4px 0 12px" }}>Alerts start at rank 1 and escalate upwards if nobody responds. Critical alerts go to physicians first, and to a nurse if no physician is on duty.</p>
      <div className="stack" style={{ ["--gap" as string]: "16px" }}>
        {ranks.map((rank) => (
          <div key={rank}>
            <p className="eyebrow" style={{ marginBottom: 6 }}>{RANK_LABEL[rank] ?? `Rank ${rank}`}</p>
            <div className="stack" style={{ ["--gap" as string]: "8px" }}>
              {roster.filter((m) => m.escalation_rank === rank).map((m) => {
                const canEdit = user.role === "admin" || user.staff_id === m.staff_id;
                const me = user.staff_id === m.staff_id;
                return (
                  <div key={m.staff_id} className="row nowrap between">
                    <div className="row nowrap" style={{ ["--gap" as string]: "10px", minWidth: 0 }}>
                      <span className="avatar-initials" data-on={m.on_duty} aria-hidden>{initials(m.name)}</span>
                      <div style={{ minWidth: 0 }}>
                        <div className="row nowrap" style={{ ["--gap" as string]: "4px" }}>
                          <span className={`small semibold s-truncate${m.on_duty ? "" : " muted"}`}>{m.name.replace(/ \(.*\)/, "")}</span>
                          {me && <Tag tone="brand" small>you</Tag>}
                        </div>
                        <div className="row" style={{ ["--gap" as string]: "4px" }}>{m.languages.map((l) => <Tag key={l} outline small>{l}</Tag>)}</div>
                      </div>
                    </div>
                    <MPSwitch checked={m.on_duty} disabled={!canEdit || busy === m.staff_id} onCheckedChange={() => toggle(m)}
                      label={<MPVisuallyHidden>{`${m.on_duty ? "End" : "Start"} shift for ${m.name}`}</MPVisuallyHidden>} />
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </div>
      {error && <p className="small text-danger" style={{ marginTop: 8 }} role="alert">{error}</p>}
    </MPCard>
  );
}
