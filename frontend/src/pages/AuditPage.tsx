import { IconRefresh, IconSearch } from "@tabler/icons-react";
import { MPButton, MPBox, MPTable, MPTextField } from "material-plus-ui";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { AuditEntry } from "../api/types";
import { PageHead, Tag, type Tone } from "../components/ui";
import { usePageMeta } from "../hooks/usePageMeta";

const ACTION_TONE: Record<string, Tone> = { auth: "blue", booking: "green", alert: "orange", staff: "purple" };

export function AuditPage() {
  usePageMeta("Audit log · Shtap");
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState("");
  const latest = useRef(0);      // only the newest refresh may update the table

  const load = useCallback(() => {
    const id = ++latest.current;
    setLoading(true);
    setError(null);
    api.audit(500).then(
      (e) => { if (id === latest.current) setEntries(e); },
      (e: Error) => { if (id === latest.current) setError(e.message); },
    ).finally(() => { if (id === latest.current) setLoading(false); });
  }, []);
  useEffect(load, [load]);

  const f = filter.trim().toLowerCase();
  const shown = f ? entries.filter((e) => [e.actor, e.action, e.entity_id, e.detail].some((s) => s.toLowerCase().includes(f))) : entries;

  return (
    <div className="stack" style={{ ["--gap" as string]: "16px" }}>
      <PageHead title="Audit log"
        subtitle="Append-only record of logins, bookings, alert dispatch, escalation, acknowledgement and duty changes."
        action={<MPButton variant="outlined" startIcon={<IconRefresh size={16} />} onClick={load} loading={loading}>Refresh</MPButton>} />
      <MPTextField type="search" aria-label="Filter" placeholder="Filter by actor, action, id…" value={filter} onChange={setFilter}
        startIcon={<IconSearch size={16} />} fullWidth />
      {error && <p className="text-danger" role="alert">{error}</p>}
      <MPBox padded={false}>
        <div className="scroll-x">
          <MPTable striped hoverable size="sm" items={shown} getRowKey={(e) => e.id ?? `${e.at}-${e.action}`} empty={loading ? "Loading…" : "No entries"}
            aria-busy={loading || undefined} style={{ minWidth: 760 }}
            headers={[
              { key: "at", label: "Time", render: (e) => <span style={{ whiteSpace: "nowrap" }}>{new Date(e.at).toLocaleString()}</span> },
              { key: "actor", label: "Actor", render: (e) => <span className="semibold">{e.actor}</span> },
              { key: "action", label: "Action", render: (e) => <Tag tone={ACTION_TONE[e.action.split(".")[0] ?? ""] ?? "neutral"}>{e.action}</Tag> },
              { key: "entity", label: "Entity", render: (e) => <span style={{ whiteSpace: "nowrap" }}>{e.entity_type} <code>{e.entity_id}</code></span> },
              { key: "detail", label: "Detail", render: (e) => <span className="muted">{e.detail}</span> },
            ]} />
        </div>
      </MPBox>
    </div>
  );
}
