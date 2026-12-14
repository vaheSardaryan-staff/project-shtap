import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { API_PREFIX, api, authHeader } from "../api/client";
import { openEventStream, type ConnectionState } from "../api/sse";
import type { Alert, StaffMember } from "../api/types";
import { useAuth } from "../auth/AuthContext";

const PRIORITY_ORDER = { CRITICAL: 0, HIGH: 1, NORMAL: 2 } as const;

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

/** REST snapshot + live SSE updates; resyncs after every reconnect. */
export function useLiveAlerts() {
  const { logout } = useAuth();
  const [alerts, setAlerts] = useState<Map<string, Alert>>(new Map());
  const [staff, setStaff] = useState<Map<string, StaffMember>>(new Map());
  const [connection, setConnection] = useState<ConnectionState>("connecting");
  const [error, setError] = useState<string | null>(null);
  const [fresh, setFresh] = useState<Set<string>>(new Set());
  const loaded = useRef(false);
  const known = useRef<Set<string>>(new Set());

  const resync = useCallback(async () => {
    try {
      const [a, s] = await Promise.all([api.alerts(), api.staff()]);
      known.current = new Set(a.map((x) => x.alert_id));
      setAlerts(new Map(a.map((x) => [x.alert_id, x])));
      setStaff(new Map(s.map((x) => [x.staff_id, x])));
      setError(null);
      loaded.current = true;
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  const upsertAlert = useCallback((alert: Alert) => {
    const id = alert.alert_id;
    if (loaded.current && !known.current.has(id)) {
      setFresh((f) => new Set(f).add(id));
      setTimeout(() => setFresh((f) => {
        const next = new Set(f);
        next.delete(id);
        return next;
      }), 4000);
    }
    known.current.add(id);
    setAlerts((prev) => new Map(prev).set(id, alert));
  }, []);

  const upsertStaff = useCallback((member: StaffMember) => {
    setStaff((prev) => new Map(prev).set(member.staff_id, member));
  }, []);

  useEffect(() => {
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

  const sorted = useMemo(() => sortAlerts(alerts.values()), [alerts]);
  const roster = useMemo(
    () => [...staff.values()].sort((a, b) => a.escalation_rank - b.escalation_rank || a.staff_id.localeCompare(b.staff_id)),
    [staff],
  );
  return { alerts: sorted, staff, roster, connection, error, fresh, upsertAlert, upsertStaff, resync };
}
