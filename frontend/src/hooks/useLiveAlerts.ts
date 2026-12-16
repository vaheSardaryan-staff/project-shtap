import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { API_PREFIX, api, authHeader } from "../api/client";
import { openEventStream, type ConnectionState } from "../api/sse";
import type { Alert, StaffMember } from "../api/types";
import { useAuth } from "../auth/AuthContext";

const PRIORITY_ORDER = { CRITICAL: 0, HIGH: 1, NORMAL: 2 } as const;

/** While the live stream is down, the list is refreshed over plain HTTP this often. */
export const POLL_MS = 30_000;

/** Still waiting for someone to take it: neither acknowledged nor resolved. */
export function isOpen(alert: Pick<Alert, "status">): boolean {
  return alert.status !== "ACKNOWLEDGED" && alert.status !== "RESOLVED";
}

export function sortAlerts(alerts: Iterable<Alert>): Alert[] {
  return [...alerts].sort((a, b) => {
    const openA = isOpen(a) ? 0 : 1;
    const openB = isOpen(b) ? 0 : 1;
    return openA - openB
      || PRIORITY_ORDER[a.priority] - PRIORITY_ORDER[b.priority]
      || a.created_at.localeCompare(b.created_at);
  });
}

/**
 * REST snapshot + live SSE updates. The snapshot is fetched at once (not only when the stream opens), again after
 * every reconnect, and every POLL_MS while the stream is down, so a blocked /events still shows the queue.
 */
export function useLiveAlerts() {
  const { logout } = useAuth();
  const [alerts, setAlerts] = useState<Map<string, Alert>>(new Map());
  const [staff, setStaff] = useState<Map<string, StaffMember>>(new Map());
  const [connection, setConnection] = useState<ConnectionState>("connecting");
  const [error, setError] = useState<string | null>(null);
  const [fresh, setFresh] = useState<Set<string>>(new Set());
  // The first list has arrived: until then the page shows a loading state, not "No alerts yet".
  const [loaded, setLoaded] = useState(false);
  const ready = useRef(false);   // the same, for the callbacks
  const known = useRef<Set<string>>(new Set());
  const latest = useRef(0);      // only the newest snapshot may replace the list

  /** Highlighted for a moment, and announced by the page (toast, sound, desktop notification). */
  const markFresh = useCallback((id: string) => {
    setFresh((f) => new Set(f).add(id));
    setTimeout(() => setFresh((f) => {
      const next = new Set(f);
      next.delete(id);
      return next;
    }), 4000);
  }, []);

  const resync = useCallback(async () => {
    const id = ++latest.current;
    try {
      const [a, s] = await Promise.all([api.alerts(), api.staff()]);
      if (id !== latest.current) return;
      // Open alerts that arrived while the stream was down are as new as live ones (not on the very first list).
      if (ready.current) for (const x of a) if (isOpen(x) && !known.current.has(x.alert_id)) markFresh(x.alert_id);
      for (const x of a) known.current.add(x.alert_id);
      ready.current = true;
      setAlerts(new Map(a.map((x) => [x.alert_id, x])));
      setStaff(new Map(s.map((x) => [x.staff_id, x])));
      setError(null);
      setLoaded(true);
    } catch (e) {
      if (id === latest.current) setError(e instanceof Error ? e.message : String(e));
    }
  }, [markFresh]);

  const upsertAlert = useCallback((alert: Alert) => {
    const id = alert.alert_id;
    if (ready.current && !known.current.has(id)) markFresh(id);
    known.current.add(id);
    setAlerts((prev) => new Map(prev).set(id, alert));
  }, [markFresh]);

  const upsertStaff = useCallback((member: StaffMember) => {
    setStaff((prev) => new Map(prev).set(member.staff_id, member));
  }, []);

  useEffect(() => {
    void resync();
    let wasOpen = false;
    const close = openEventStream({
      url: `${API_PREFIX}/events`,
      headers: authHeader,
      onUnauthorized: logout,
      onState: (state) => {
        setConnection(state);
        if (state === "open") {
          void resync();
          wasOpen = true;
        }
      },
      onMessage: (msg) => {
        if (msg.event === "alert") upsertAlert(JSON.parse(msg.data) as Alert);
        else if (msg.event === "staff") upsertStaff(JSON.parse(msg.data) as StaffMember);
        else if (msg.event === "resync" && wasOpen) void resync();
      },
    });
    return close;
  }, [logout, resync, upsertAlert, upsertStaff]);

  // Also until a first list has arrived, so a failed first load is retried even with the stream up.
  useEffect(() => {
    if (connection === "open" && loaded) return;
    const id = setInterval(() => void resync(), POLL_MS);
    return () => clearInterval(id);
  }, [connection, loaded, resync]);

  const sorted = useMemo(() => sortAlerts(alerts.values()), [alerts]);
  const roster = useMemo(
    () => [...staff.values()].sort((a, b) => a.escalation_rank - b.escalation_rank || a.staff_id.localeCompare(b.staff_id)),
    [staff],
  );
  return { alerts: sorted, staff, roster, connection, error, fresh, loaded, upsertAlert, upsertStaff, resync };
}
