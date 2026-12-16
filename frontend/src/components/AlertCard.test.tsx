import { act, fireEvent, renderHook, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";
import type { Alert } from "../api/types";
import { notificationText, useDesktopAlerts } from "../hooks/useDesktopAlerts";
import { isOpen, sortAlerts } from "../hooks/useLiveAlerts";
import { alert } from "../test/fixtures";
import { renderUi as render } from "../test/render";
import { AlertCard, isInProgress, OUTCOME_LABEL, OUTCOMES } from "./AlertCard";
import { duration } from "./ResponsePanel";

const staff = new Map([["N-01", { staff_id: "N-01", name: "Triage Nurse A. Hakobyan", role: "triage_nurse", languages: ["hy"], on_duty: true, escalation_rank: 1 }]]);

function card(a: Alert, handlers: Partial<Parameters<typeof AlertCard>[0]> = {}) {
  const onAcknowledge = vi.fn().mockResolvedValue(undefined);
  const onAttempt = vi.fn().mockResolvedValue(undefined);
  const onResolve = vi.fn().mockResolvedValue(undefined);
  render(<AlertCard alert={a} staff={staff} canAcknowledge isMine fresh={false} minAttempts={3}
    onAcknowledge={onAcknowledge} onAttempt={onAttempt} onResolve={onResolve} {...handlers} />);
  return { onAcknowledge, onAttempt, onResolve };
}

const handling = (over: Partial<Alert> = {}) =>
  alert({ status: "ACKNOWLEDGED", acknowledged_by: "N-01", details: { booking_status: "INTERCEPTED_CALLBACK" }, ...over });

describe("closing the loop on the alert card", () => {
  it("an open alert offers only “I’m handling this”", () => {
    card(alert());
    expect(screen.getByRole("button", { name: /I’m handling this/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Record outcome/ })).not.toBeInTheDocument();
  });

  it("a request being handled says the outcome is missing and logs an unanswered call", async () => {
    const { onAttempt } = card(handling());
    expect(screen.getByTestId("still-open")).toHaveTextContent("Outcome not recorded yet");
    expect(screen.getByText(/Being handled by Triage Nurse A. Hakobyan/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /No answer/ }));
    await waitFor(() => expect(onAttempt).toHaveBeenCalledTimes(1));
  });

  it("“could not reach” stays disabled until three calls are logged", () => {
    card(handling({ contact_attempts: 1 }));
    fireEvent.click(screen.getByRole("button", { name: /Record outcome/ }));
    const notReached = screen.getByRole("radio", { name: /Could not reach the patient/ });
    expect(notReached).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByText("After 3 unanswered calls (1 so far)")).toBeInTheDocument();
    expect(screen.getByTestId("attempts")).toHaveTextContent("1 unanswered call");
  });

  it("an urgent “could not reach” needs a note on what was done next", async () => {
    const { onResolve } = card(handling({ contact_attempts: 3 }));
    fireEvent.click(screen.getByRole("button", { name: /Record outcome/ }));
    fireEvent.click(screen.getByRole("radio", { name: /Could not reach the patient/ }));
    const save = screen.getByRole("button", { name: /Save and close/ });
    expect(save).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Note (required)"), { target: { value: "SMS sent; passed to the physician" } });
    fireEvent.click(screen.getByRole("checkbox", { name: /Safety-net advice given/ }));
    fireEvent.click(save);
    await waitFor(() => expect(onResolve).toHaveBeenCalledWith(expect.anything(), "NOT_REACHED", "SMS sent; passed to the physician", true));
  });

  it("“other” cannot be saved without a note; advice can", async () => {
    const { onResolve } = card(handling());
    fireEvent.click(screen.getByRole("button", { name: /Record outcome/ }));
    fireEvent.click(screen.getByRole("radio", { name: /^Other/ }));
    expect(screen.getByRole("button", { name: /Save and close/ })).toBeDisabled();
    fireEvent.click(screen.getByRole("radio", { name: /Advice given/ }));
    fireEvent.click(screen.getByRole("button", { name: /Save and close/ }));
    await waitFor(() => expect(onResolve).toHaveBeenCalledWith(expect.anything(), "ADVICE_GIVEN", "", false));
  });

  it("a resolved alert shows its outcome and offers no more actions", () => {
    card(handling({ status: "RESOLVED", outcome: { code: "SEEN_TODAY", by: "N-01", at: new Date().toISOString(), note: "14:30", safety_net: true } }));
    expect(screen.getByTestId("outcome")).toHaveTextContent("Seen or booked today");
    expect(screen.getByTestId("outcome")).toHaveTextContent("safety-net advice given");
    expect(screen.getByText(/Resolved by Triage Nurse A. Hakobyan/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Record outcome|No answer|I’m handling this/ })).not.toBeInTheDocument();
  });
});

describe("alert states and labels", () => {
  it("open, in progress and resolved are told apart, and resolved sorts with the closed ones", () => {
    expect(isOpen(alert({ status: "ESCALATED" }))).toBe(true);
    expect(isOpen(alert({ status: "RESOLVED" }))).toBe(false);
    expect(isInProgress(alert({ status: "ACKNOWLEDGED" }))).toBe(true);
    expect(isInProgress(alert({ status: "RESOLVED" }))).toBe(false);
    const sorted = sortAlerts([alert({ alert_id: "r", status: "RESOLVED", priority: "CRITICAL" }), alert({ alert_id: "o", priority: "NORMAL" })]);
    expect(sorted.map((a) => a.alert_id)).toEqual(["o", "r"]);
  });

  it("every outcome has a label", () => {
    expect(OUTCOMES).toHaveLength(6);
    expect(OUTCOME_LABEL.EMERGENCY_CARE).toBe("Sent to emergency care");
  });

  it("durations read naturally", () => {
    expect(duration(null)).toBe("—");
    expect(duration(45)).toBe("45 s");
    expect(duration(180)).toBe("3 min");
    expect(duration(3900)).toBe("1 h 5 min");
  });
});

describe("desktop alerts", () => {
  it("a system notification never carries patient details", () => {
    for (const p of ["CRITICAL", "HIGH"] as const) {
      const { title, body } = notificationText(p);
      expect(`${title} ${body}`).toMatch(/Open Shtap/);
      expect(`${title} ${body}`).not.toMatch(/P\d|pathway|chest|stroke/i);
    }
  });

  it("notifies only for urgent alerts, only when enabled and the tab is hidden", async () => {
    const shown: string[] = [];
    class FakeNotification {
      static permission: NotificationPermission = "default";
      static requestPermission = vi.fn(async () => { FakeNotification.permission = "granted"; return "granted" as NotificationPermission; });
      onclick: (() => void) | null = null;
      constructor(title: string) { shown.push(title); }
      close() {}
    }
    vi.stubGlobal("Notification", FakeNotification);
    const hidden = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
    const { result } = renderHook(() => useDesktopAlerts());
    act(() => result.current.announce({ alert_id: "a", priority: "CRITICAL" }));
    expect(shown).toEqual([]);                                   // not enabled yet
    await act(() => result.current.enableDesktop(true));
    expect(FakeNotification.requestPermission).toHaveBeenCalled();
    act(() => result.current.announce({ alert_id: "b", priority: "NORMAL" }));
    act(() => result.current.announce({ alert_id: "c", priority: "CRITICAL" }));
    expect(shown).toEqual(["Critical alert in Shtap"]);
    hidden.mockReturnValue("visible");
    act(() => result.current.announce({ alert_id: "d", priority: "HIGH" }));
    expect(shown).toHaveLength(1);                               // the page itself shows it
    hidden.mockRestore();
    vi.unstubAllGlobals();
  });

  it("a browser that refuses to construct a notification (Android Chrome) does not break the page", async () => {
    const Throwing = Object.assign(function Notification() { throw new TypeError("Illegal constructor"); }, {
      permission: "granted" as NotificationPermission,
      requestPermission: vi.fn(async () => "granted" as NotificationPermission),
    });
    vi.stubGlobal("Notification", Throwing);
    const hidden = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
    const { result } = renderHook(() => useDesktopAlerts());
    await act(() => result.current.enableDesktop(true));
    expect(() => act(() => result.current.announce({ alert_id: "a", priority: "CRITICAL" }))).not.toThrow();
    hidden.mockRestore();
    vi.unstubAllGlobals();
  });

  it("does not claim sound works after a reload until the page has been clicked", () => {
    localStorage.setItem("shtap.alerts.sound", "on");
    const { result } = renderHook(() => useDesktopAlerts());
    expect(result.current.sound).toBe(true);
    expect(result.current.audible).toBe(false);                   // the dashboard says it is muted by the browser
    localStorage.clear();
  });

  it("a refused permission leaves desktop alerts off", async () => {
    const Denied = Object.assign(function Notification() { /* never constructed */ }, {
      permission: "default" as NotificationPermission,
      requestPermission: vi.fn(async () => "denied" as NotificationPermission),
    });
    vi.stubGlobal("Notification", Denied);
    const { result } = renderHook(() => useDesktopAlerts());
    await act(() => result.current.enableDesktop(true));
    expect(result.current.desktop).toBe(false);
    expect(result.current.permission).toBe("denied");
    vi.unstubAllGlobals();
  });
});
