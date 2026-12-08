import { screen } from "@testing-library/react";
import { renderUi as render } from "../test/render";
import { booking, finding, triage } from "../test/fixtures";
import { ResultCard } from "./ResultCard";
import { ackWindowSeconds, deadlineText, relativeTime } from "./AlertCard";
import { languageLabel } from "./PipelineSteps";

describe("ResultCard", () => {
  it("leads an urgent check-only result with the instruction and no booking prompt", () => {
    render(<ResultCard result={triage()} lang="en" />);
    expect(screen.getByRole("heading", { name: "Get urgent medical help now" })).toBeInTheDocument();
    expect(screen.getByText("Nothing was booked and staff were not notified.")).toBeInTheDocument();
    expect(screen.queryByText(/Request appointment/)).not.toBeInTheDocument();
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
    expect(screen.getByTestId("urgency-undetermined")).toHaveTextContent("Urgency could not be determined");
    expect(screen.queryByText("Non-urgent")).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Priority 5/)).not.toBeInTheDocument();
  });

  it("offers booking on a non-urgent check-only result", () => {
    render(<ResultCard lang="en" result={triage({
      priority: { level: 4, code: "STANDARD", color: "GREEN", label: "Standard", score: 30, max_wait_minutes: 240, raised_by_rule: false },
    })} />);
    expect(screen.getByRole("heading", { name: "Advice only: nothing was booked" })).toBeInTheDocument();
    expect(screen.getByText(/use “Request appointment”/)).toBeInTheDocument();
  });

  it("shows a recorded request with reference and localised labels", () => {
    render(<ResultCard lang="ru" result={triage()} booking={booking({ status: "CONFIRMED" })} />);
    expect(screen.getByRole("heading", { name: "Заявка на приём зарегистрирована" })).toBeInTheDocument();
    expect(screen.getByText("BK-1")).toBeInTheDocument();
    expect(screen.getByText(/Предлагаемое время/)).toBeInTheDocument();
  });

  it("shows modifiers in the result language", () => {
    render(<ResultCard lang="ru" result={triage({ findings: [finding({ term: "Боль в груди", modifiers: ["radiating", "severe"] })] })} />);
    expect(screen.getByText("отдаёт · сильно")).toBeInTheDocument();
    expect(screen.queryByText(/radiating/)).not.toBeInTheDocument();
  });

  it("highlights the words each finding was read from, in the patient's own text", () => {
    const text = "Kurcqs uzhex cavum 😟, jermutyun chunem";
    render(<ResultCard lang="hy" result={triage({
      source_text: text,
      highlights: [
        { start: 0, end: 18, status: "present", key: "chest_pain", term: "Կրծքավանդակի ցավ", approximate: false },
        { start: 22, end: 31, status: "negated", key: "fever", term: "Տենդ", approximate: false },   // after an emoji
      ],
    })} />);
    const message = screen.getByTestId("highlighted-message");
    expect(message).toHaveTextContent(text);
    const marks = message.querySelectorAll("mark");
    expect([...marks].map((m) => [m.textContent, m.dataset.status])).toEqual([
      ["Kurcqs uzhex cavum", "present"], ["jermutyun", "negated"],
    ]);
  });

  it("names romanized input in the pipeline", () => {
    const language = { detected: "hy", confidence: 1, mixed: false, response_language: "hy" as const };
    expect(languageLabel({ ...language, romanized: true })).toBe("Armenian (Latin letters)");
    expect(languageLabel(language)).toBe("Armenian");
    expect(languageLabel({ ...language, mixed: true })).toBe("Armenian (mixed)");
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
    render(<ResultCard lang="en" result={triage({ requires_human_review: true, review_reasons: ["low_extraction_confidence"] })} />);
    expect(screen.getByText(/only matched approximately/)).toBeInTheDocument();
  });

  it("asks for a better description instead of a verdict when nothing was recognised", () => {
    const result = triage({
      priority: { level: 5, code: "NON_URGENT", color: "BLUE", label: "Non-urgent", score: 0, max_wait_minutes: 1440, raised_by_rule: false },
      findings: [], requires_human_review: true, review_reasons: ["no_recognised_symptoms"],
      recommendation: "No current symptoms were recognised in this description, so its urgency could not be assessed.",
    });
    render(<ResultCard lang="en" result={result} />);
    expect(screen.getByRole("heading", { name: "We couldn't recognise any symptoms" })).toBeInTheDocument();
    expect(screen.getByText("Nothing was booked and staff were not notified.")).toBeInTheDocument();
    expect(screen.getByTestId("urgency-undetermined")).toHaveTextContent("Add a sentence about what you feel");
    expect(screen.getByTestId("advice")).toHaveTextContent("could not be assessed");
    expect(screen.queryByText("Non-urgent")).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Priority 5/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Request appointment/)).not.toBeInTheDocument();
  });
});

describe("alert time helpers", () => {
  const now = Date.parse("2026-12-02T10:00:30Z");
  it("formats age and deadline", () => {
    expect(relativeTime("2026-12-02T10:00:00Z", now)).toBe("30s ago");
    expect(deadlineText("2026-12-02T10:01:00Z", now)).toEqual({ text: "30s to acknowledge", overdue: false });
    expect(deadlineText("2026-12-02T09:59:00Z", now).overdue).toBe(true);
  });

  it("sizes the deadline ring from the alert's own window, not the default timeout", () => {
    const sent = { at: "2026-12-02T10:00:00Z", event: "dispatched", detail: "" };
    expect(ackWindowSeconds({ priority: "CRITICAL", ack_deadline: "2026-12-02T10:00:20Z", history: [sent] })).toBe(20);
    expect(ackWindowSeconds({ priority: "HIGH", ack_deadline: null, history: [sent] })).toBe(300);
    expect(ackWindowSeconds({ priority: "NORMAL", ack_deadline: "2026-12-02T10:30:00Z", history: [] })).toBe(1800);
  });
});
