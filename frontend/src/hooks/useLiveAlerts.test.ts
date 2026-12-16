import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { beforeEach, vi } from "vitest";
import { api } from "../api/client";
import type { StreamOptions } from "../api/sse";
import { AuthProvider } from "../auth/AuthContext";
import { alert } from "../test/fixtures";
import { sortAlerts, useLiveAlerts } from "./useLiveAlerts";

let stream: StreamOptions | null = null;
vi.mock("../api/sse", async (original) => ({
  ...(await original<typeof import("../api/sse")>()),
  openEventStream: (opts: StreamOptions) => { stream = opts; return () => undefined; },
}));

const wrapper = ({ children }: { children: ReactNode }) => createElement(AuthProvider, null, children);

describe("sortAlerts", () => {
  it("puts open before acknowledged, then by priority, then oldest first", () => {
    const sorted = sortAlerts([
      alert({ alert_id: "done", priority: "CRITICAL", status: "ACKNOWLEDGED" }),
      alert({ alert_id: "normal", priority: "NORMAL" }),
      alert({ alert_id: "high-new", priority: "HIGH", created_at: "2026-12-02T10:05:00Z" }),
      alert({ alert_id: "high-old", priority: "HIGH", created_at: "2026-12-02T10:01:00Z" }),
      alert({ alert_id: "crit", priority: "CRITICAL" }),
    ]);
    expect(sorted.map((a) => a.alert_id)).toEqual(["crit", "high-old", "high-new", "normal", "done"]);
  });
});

describe("useLiveAlerts", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    stream = null;
    vi.spyOn(api, "staff").mockResolvedValue([]);
  });

  it("loads the list over plain HTTP at once, without waiting for the live stream", async () => {
    vi.spyOn(api, "alerts").mockResolvedValue([alert({ alert_id: "A1" })]);
    const { result } = renderHook(() => useLiveAlerts(), { wrapper });
    expect(result.current.loaded).toBe(false);                      // the page shows "loading", not "No alerts yet"
    await waitFor(() => expect(result.current.loaded).toBe(true));
    expect(result.current.alerts.map((a) => a.alert_id)).toEqual(["A1"]);
    expect(result.current.connection).toBe("connecting");
    expect(result.current.fresh.size).toBe(0);                      // the first list is not "new"
  });

  it("treats open alerts that arrived during a reconnect as new", async () => {
    const alerts = vi.spyOn(api, "alerts").mockResolvedValue([alert({ alert_id: "A1" })]);
    const { result } = renderHook(() => useLiveAlerts(), { wrapper });
    await waitFor(() => expect(result.current.loaded).toBe(true));
    act(() => stream!.onState("open"));
    await waitFor(() => expect(alerts).toHaveBeenCalledTimes(2));
    expect(result.current.fresh.size).toBe(0);

    act(() => stream!.onState("reconnecting"));
    alerts.mockResolvedValue([
      alert({ alert_id: "A1" }),
      alert({ alert_id: "A2", priority: "CRITICAL" }),                         // raised while the stream was down
      alert({ alert_id: "A3", status: "ACKNOWLEDGED", acknowledged_by: "D-02" }), // already taken: nothing to announce
    ]);
    act(() => stream!.onState("open"));
    await waitFor(() => expect(result.current.alerts).toHaveLength(3));
    expect([...result.current.fresh]).toEqual(["A2"]);
  });

  it("an alert pushed live after the first list is new", async () => {
    vi.spyOn(api, "alerts").mockResolvedValue([]);
    const { result } = renderHook(() => useLiveAlerts(), { wrapper });
    await waitFor(() => expect(result.current.loaded).toBe(true));
    act(() => stream!.onMessage({ event: "alert", data: JSON.stringify(alert({ alert_id: "A9" })) }));
    expect([...result.current.fresh]).toEqual(["A9"]);
  });
});
