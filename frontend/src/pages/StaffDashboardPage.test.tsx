import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, vi } from "vitest";
import { api } from "../api/client";
import type { ConnectionState } from "../api/sse";
import type { Alert, StaffMember } from "../api/types";
import { AuthProvider } from "../auth/AuthContext";
import { alert } from "../test/fixtures";
import { renderUi as render } from "../test/render";
import { StaffDashboardPage } from "./StaffDashboardPage";

const people: StaffMember[] = [
  { staff_id: "D-01", name: "Dr. S. Grigoryan (ED physician)", role: "physician", languages: ["hy"], on_duty: true, escalation_rank: 2 },
  { staff_id: "D-99", name: "Dr. L. Sargsyan (Senior on-call)", role: "physician", languages: ["hy"], on_duty: true, escalation_rank: 3 },
];
const live = {
  alerts: [] as Alert[], connection: "open" as ConnectionState, loaded: true, error: null as string | null,
};
vi.mock("../hooks/useLiveAlerts", async (original) => ({
  ...(await original<typeof import("../hooks/useLiveAlerts")>()),
  useLiveAlerts: () => ({
    ...live, staff: new Map(people.map((p) => [p.staff_id, p])), roster: people, fresh: new Set<string>(),
    upsertAlert: vi.fn(), upsertStaff: vi.fn(), resync: vi.fn(),
  }),
}));

function renderDashboard() {
  sessionStorage.setItem("triage.session", JSON.stringify({
    token: "tok", expiresAt: Date.now() + 60_000,
    user: { username: "dr.grigoryan", display_name: "Dr. S. Grigoryan", role: "physician", staff_id: "D-01" },
  }));
  return render(<AuthProvider><StaffDashboardPage /></AuthProvider>);
}

const waiting = alert({ alert_id: "ALR-7", priority: "CRITICAL", assigned_to: "D-01", details: { contact_name: "Anna Petrosyan" } });

describe("StaffDashboardPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    Object.assign(live, { alerts: [waiting], connection: "open", loaded: true, error: null });
    vi.spyOn(api, "alertPolicy").mockRejectedValue(new Error("not needed"));
    vi.spyOn(api, "alertMetrics").mockRejectedValue(new Error("not needed"));
    vi.spyOn(api, "telegramStatus").mockRejectedValue(new Error("not needed"));
  });

  it("says who got there first when another clinician took the alert, and keeps the view", async () => {
    vi.spyOn(api, "acknowledge").mockResolvedValue({ ...waiting, status: "ACKNOWLEDGED", acknowledged_by: "D-99" });
    renderDashboard();
    fireEvent.click(screen.getByRole("button", { name: /I’m handling this/ }));
    expect(await screen.findByText(/Already taken by/)).toHaveTextContent("Already taken by Dr. L. Sargsyan");
    expect(screen.queryByText(/You’re handling/)).not.toBeInTheDocument();
    expect(screen.getByText(/^Not yet acknowledged/)).toBeInTheDocument();          // still the waiting view
  });

  it("moves to In progress when the acknowledgement is the user's own", async () => {
    vi.spyOn(api, "acknowledge").mockResolvedValue({ ...waiting, status: "ACKNOWLEDGED", acknowledged_by: "D-01" });
    renderDashboard();
    fireEvent.click(screen.getByRole("button", { name: /I’m handling this/ }));
    expect(await screen.findByText(/You’re handling/)).toHaveTextContent("Anna Petrosyan");
    await waitFor(() => expect(screen.getByText(/^Requests you are handling/)).toBeInTheDocument());
  });

  it("shows a loading state until the first list arrives, not an empty queue", () => {
    Object.assign(live, { alerts: [], connection: "connecting", loaded: false });
    renderDashboard();
    expect(screen.getByTestId("queue-loading")).toHaveTextContent("Loading the queue");
    expect(screen.queryByText("No alerts yet")).not.toBeInTheDocument();
    expect(screen.queryByTestId("not-live")).not.toBeInTheDocument();
  });

  it("says plainly when the live connection is down", () => {
    Object.assign(live, { alerts: [], connection: "reconnecting", loaded: true });
    renderDashboard();
    expect(screen.getByTestId("not-live")).toHaveTextContent("Live updates are not connected");
    expect(screen.getByText("No alerts yet")).toBeInTheDocument();
    expect(screen.queryByText(/appears here instantly/)).not.toBeInTheDocument();
  });

  it("puts the waiting count and the page in the tab title", () => {
    renderDashboard();
    expect(document.title).toBe("(1) Alert queue · Shtap");
  });
});
