import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, vi } from "vitest";
import { api, ApiError } from "../api/client";
import type { BookingResponse } from "../api/types";
import { booking, triage } from "../test/fixtures";
import { renderUi } from "../test/render";
import { sameRequest, SymptomCheckerPage } from "./SymptomCheckerPage";

const render = (ui: React.ReactNode) => renderUi(<MemoryRouter>{ui}</MemoryRouter>);

const routine = () => triage({
  priority: { level: 4, code: "STANDARD", color: "GREEN", label: "Standard", score: 30, max_wait_minutes: 240, raised_by_rule: false },
  recommendation: "Book a routine appointment.",
});

async function checkSymptoms(text = "runny nose") {
  fireEvent.change(screen.getByLabelText("Symptoms"), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Check urgency" }));
  return screen.findByRole("dialog");
}

describe("SymptomCheckerPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(navigator, "languages", "get").mockReturnValue(["en-GB"]);
  });
  afterEach(() => localStorage.clear());

  it("sends one request when Enter is pressed twice in the contact form", async () => {
    vi.spyOn(api, "triage").mockResolvedValue(routine());
    let answer: (b: BookingResponse) => void = () => undefined;
    const book = vi.spyOn(api, "book").mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    render(<SymptomCheckerPage />);
    const dialog = await checkSymptoms();
    fireEvent.click(within(dialog).getByRole("button", { name: "Request appointment" }));
    fireEvent.change(screen.getByLabelText("Your name"), { target: { value: "Anna" } });
    fireEvent.change(screen.getByLabelText("Phone number"), { target: { value: "+374 10 123456" } });
    const phone = screen.getByLabelText("Phone number");
    fireEvent.keyDown(phone, { key: "Enter" });
    fireEvent.keyDown(phone, { key: "Enter" });
    fireEvent.click(within(dialog).getByRole("button", { name: /Send request/ }));
    expect(book).toHaveBeenCalledTimes(1);
    answer(booking({ booking_id: "BKG-AAAAAAAAAAAA", triage: routine() }));
    // The Send button is gone: focus goes to the outcome, so a screen reader reads it.
    await waitFor(() => expect(screen.getByRole("heading", { name: "Appointment request recorded" })).toHaveFocus());
  });

  it("a changed patient detail makes the result a previous one, and booking needs a new check", async () => {
    vi.spyOn(api, "triage").mockResolvedValue(routine());
    render(<SymptomCheckerPage />);
    let dialog = await checkSymptoms();
    expect(within(dialog).getByRole("button", { name: "Request appointment" })).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());

    // Same text, another age: the result no longer describes what is on the form.
    fireEvent.change(screen.getByLabelText("Age (years)"), { target: { value: "60" } });
    fireEvent.click(screen.getByRole("button", { name: "Show last result" }));
    dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByTestId("stale-result")).toHaveTextContent("patient details have changed");
    expect(within(dialog).queryByRole("button", { name: "Request appointment" })).not.toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());

    // Back to what was checked: the result is current again.
    fireEvent.change(screen.getByLabelText("Age (years)"), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Show last result" }));
    dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByTestId("stale-result")).not.toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Request appointment" })).toBeInTheDocument();
  });

  it("compares every detail, with the conditions in any order", () => {
    const base = { text: "cough", patient: { comorbidities: ["asthma", "diabetes"] } };
    expect(sameRequest(base, { text: "cough", patient: { comorbidities: ["diabetes", "asthma"] } })).toBe(true);
    expect(sameRequest(base, { ...base, patient: { ...base.patient, age_years: 60 } })).toBe(false);
    expect(sameRequest(base, { ...base, patient: { ...base.patient, sex: "female" } })).toBe(false);
    expect(sameRequest(base, { ...base, patient: { ...base.patient, pregnant: true } })).toBe(false);
    expect(sameRequest(base, { ...base, patient: { ...base.patient, postpartum: true } })).toBe(false);
    expect(sameRequest(base, { ...base, patient: { comorbidities: ["asthma"] } })).toBe(false);
    expect(sameRequest(base, { ...base, text: "a cough" })).toBe(false);
  });

  it("explains a failure in the page's language, not the client's English message", async () => {
    vi.spyOn(navigator, "languages", "get").mockReturnValue(["ru-RU"]);
    vi.spyOn(api, "triage").mockRejectedValue(new ApiError(0, "Cannot reach the server. Is the backend running?"));
    render(<SymptomCheckerPage />);
    fireEvent.change(screen.getByLabelText("Симптомы"), { target: { value: "кашель" } });
    const button = screen.getByRole("button", { name: "Проверить срочность" });
    fireEvent.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent("Не удаётся связаться с Shtap");
    expect(screen.queryByText(/Cannot reach the server/)).not.toBeInTheDocument();
    expect(document.documentElement.lang).toBe("ru");
    expect(document.title).toBe("Проверка симптомов · Shtap");
  });

  it("keeps the button focusable while it checks", async () => {
    let answer: (r: ReturnType<typeof triage>) => void = () => undefined;
    const call = vi.spyOn(api, "triage").mockReturnValue(new Promise((resolve) => { answer = resolve; }));
    render(<SymptomCheckerPage />);
    fireEvent.change(screen.getByLabelText("Symptoms"), { target: { value: "cough" } });
    const button = screen.getByRole("button", { name: "Check urgency" });
    button.focus();
    fireEvent.click(button);
    expect(button).not.toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
    expect(button).toHaveFocus();
    fireEvent.click(button);                                       // a second click while busy sends nothing
    expect(call).toHaveBeenCalledTimes(1);
    answer(routine());
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });
});
