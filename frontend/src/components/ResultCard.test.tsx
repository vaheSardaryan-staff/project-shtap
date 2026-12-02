import { screen } from "@testing-library/react";
import { renderUi as render } from "../test/render";
import { booking, finding, triage } from "../test/fixtures";
import { ResultCard } from "./ResultCard";
import { deadlineText, relativeTime } from "./AlertCard";

describe("ResultCard", () => {
  it("leads with the outcome, then advice, urgency and findings", () => {
    render(<ResultCard result={triage()} lang="en" />);
    expect(screen.getByRole("heading", { name: "Advice only: nothing was booked" })).toBeInTheDocument();
    expect(screen.getByTestId("advice")).toHaveTextContent("Call now");
    expect(screen.getByLabelText(/Priority 2/)).toHaveTextContent("P2");
    expect(screen.getByText("Very urgent")).toBeInTheDocument();
    expect(screen.getByText("Chest pain")).toBeInTheDocument();
  });

  it("holds a non-urgent request for review without routine or self-care advice", () => {
    const result = triage({
      priority: { level: 5, code: "NON_URGENT", color: "BLUE", label: "Non-urgent", score: 0, max_wait_minutes: 1440, raised_by_rule: false },
      recommendation: "Non-urgent. Self-care is appropriate.", findings: [],
      requires_human_review: true, review_reasons: ["no_recognised_symptoms"],
    });
    render(<ResultCard lang="en" result={result} booking={booking({ status: "PENDING_NURSE_REVIEW", triage: result })} />);
    expect(screen.getByRole("heading", { name: "Your request is on hold for nurse review" })).toBeInTheDocument();
    expect(screen.getByText("No appointment has been scheduled.")).toBeInTheDocument();
    expect(screen.queryByText(/Self-care/)).not.toBeInTheDocument();
    expect(screen.getByText("Provisional: not yet assessed by a nurse")).toBeInTheDocument();
  });

  it("shows a recorded request with reference and localised labels", () => {
    render(<ResultCard lang="ru" result={triage()} booking={booking({ status: "CONFIRMED" })} />);
    expect(screen.getByRole("heading", { name: "Заявка на приём зарегистрирована" })).toBeInTheDocument();
    expect(screen.getByText("BK-1")).toBeInTheDocument();
    expect(screen.getByText(/Предлагаемое время/)).toBeInTheDocument();
  });

  it("separates negated and historical findings", () => {
    render(<ResultCard lang="ru" result={triage({
      findings: [],
      negated_findings: [finding({ key: "fever", term: "Лихорадка", negation_cue: "нет" })],
      historical_findings: [finding({ temporal_cue: "в прошлом году", term: "Боль в груди" })],
    })} />);
    expect(screen.getByText("Отмечено как отсутствующее")).toBeInTheDocument();
    expect(screen.getByText("В анамнезе (не сейчас)")).toBeInTheDocument();
    expect(screen.getByText("в прошлом году")).toBeInTheDocument();
  });

  it("explains why a human review is needed", () => {
    render(<ResultCard lang="en" result={triage({ requires_human_review: true, review_reasons: ["no_recognised_symptoms"] })} />);
    expect(screen.getByText(/no symptoms were recognised/)).toBeInTheDocument();
  });
});

describe("alert time helpers", () => {
  const now = Date.parse("2026-12-02T10:00:30Z");
  it("formats age and deadline", () => {
    expect(relativeTime("2026-12-02T10:00:00Z", now)).toBe("30s ago");
    expect(deadlineText("2026-12-02T10:01:00Z", now)).toEqual({ text: "30s to acknowledge", overdue: false });
    expect(deadlineText("2026-12-02T09:59:00Z", now).overdue).toBe(true);
  });
});
