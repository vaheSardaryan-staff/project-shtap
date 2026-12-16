import { screen } from "@testing-library/react";
import { vi } from "vitest";
import { renderUi as render } from "../test/render";
import { ErrorBoundary } from "./ErrorBoundary";

function Broken(): never {
  throw new Error("boom");
}

describe("ErrorBoundary", () => {
  it("shows the emergency numbers and a reload button instead of an empty page", () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);   // React reports the caught error
    render(<ErrorBoundary lang="hy"><Broken /></ErrorBoundary>);
    const crash = screen.getByTestId("crash");
    expect(crash).toHaveAttribute("lang", "hy");
    expect(screen.getByRole("heading", { name: "Ինչ-որ բան այն չէ" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "103" })).toHaveAttribute("href", "tel:103");
    expect(screen.getByRole("link", { name: "112" })).toHaveAttribute("href", "tel:112");
    expect(screen.getByRole("button", { name: "Վերաբեռնել էջը" })).toBeInTheDocument();
    vi.restoreAllMocks();
  });

  it("clears the error when the page changes", () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const { rerender } = render(<ErrorBoundary lang="en" resetKey="/staff"><Broken /></ErrorBoundary>);
    expect(screen.getByTestId("crash")).toBeInTheDocument();
    rerender(<ErrorBoundary lang="en" resetKey="/knowledge"><p>knowledge</p></ErrorBoundary>);
    expect(screen.getByText("knowledge")).toBeInTheDocument();
    vi.restoreAllMocks();
  });
});
