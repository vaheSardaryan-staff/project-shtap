import { MPCard } from "material-plus-ui";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { AlertMetrics, AlertPriority, Outcome } from "../api/types";
import { PRIORITY_LEVEL } from "../theme/theme";
import { OUTCOME_LABEL } from "./AlertCard";

const PRIORITIES: { key: AlertPriority; label: string }[] = [
  { key: "CRITICAL", label: "Critical" },
  { key: "HIGH", label: "High" },
  { key: "NORMAL", label: "Normal" },
];

/** "45 s", "3 min", "1 h 5 min"; a dash when nothing was measured. */
export function duration(seconds: number | null): string {
  if (seconds === null) return "—";
  const s = Math.round(seconds);
  if (s < 90) return `${s} s`;
  const m = Math.round(s / 60);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
}

/**
 * How fast the team answered in the last 24 hours, measured from the moment each alert was raised:
 * the median time to acknowledge, how many were acknowledged inside their window, and how requests ended.
 * `version` changes whenever an alert changes, so the figures follow the queue.
 */
export function ResponsePanel({ version }: { version: string }) {
  const [metrics, setMetrics] = useState<AlertMetrics | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let live = true;
    const t = window.setTimeout(() => {
      api.alertMetrics(24).then((m) => { if (live) { setMetrics(m); setError(false); } })
        .catch(() => { if (live) setError(true); });
    }, 300);   // a burst of live updates becomes one request
    return () => { live = false; window.clearTimeout(t); };
  }, [version]);

  const outcomes = metrics
    ? (Object.entries(metrics.outcomes) as [Outcome, number][]).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1])
    : [];

  return (
    <MPCard className="response-card" data-testid="response-panel">
      <h2 className="lane-title" style={{ marginBottom: 2 }}>Response times</h2>
      <p className="xs muted" style={{ marginBottom: 10 }}>Last 24 hours, measured from when each alert was raised.</p>
      {error && <p className="xs text-danger" role="alert">Could not load the figures.</p>}
      {metrics && (
        <>
          <table className="metrics-table">
            <thead>
              <tr><th scope="col">Priority</th><th scope="col">Alerts</th><th scope="col">Median to pick up</th><th scope="col">In time</th></tr>
            </thead>
            <tbody>
              {PRIORITIES.map(({ key, label }) => {
                const p = metrics.priorities[key];
                const picked = p.in_progress + p.resolved;
                return (
                  <tr key={key} data-level={PRIORITY_LEVEL[key]} data-testid={`metrics-${key}`}>
                    <th scope="row"><span className="metrics-dot" aria-hidden />{label}</th>
                    <td>{p.raised}</td>
                    <td>{duration(p.time_to_acknowledge.median)}</td>
                    <td title={`Acknowledged within ${duration(p.target_seconds)}`}>
                      {picked ? `${p.acknowledged_within_target}/${picked}` : "—"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="xs muted" style={{ marginTop: 10 }}>
            {outcomes.length
              ? <>Outcomes: {outcomes.map(([code, n]) => `${OUTCOME_LABEL[code]} ${n}`).join(" · ")}</>
              : "No outcomes recorded yet."}
          </p>
        </>
      )}
    </MPCard>
  );
}
