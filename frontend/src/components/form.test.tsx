import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { Button, ChipButton, Disclosure, Select, TextInput } from "./form";

function Controlled({ onEnter, error }: { onEnter?: () => void; error?: string }) {
  const [v, setV] = useState("");
  return <TextInput id="phone" label="Phone number" help="Armenian or international" value={v} onChange={setV}
    onEnter={onEnter} error={error} />;
}

describe("form controls", () => {
  it("labels a field and reads its help and error with it", () => {
    render(<Controlled error="Enter a phone number." />);
    const input = screen.getByLabelText("Phone number");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAccessibleDescription("Enter a phone number. Armenian or international");
  });

  it("is valid without an error and calls onEnter on Enter", async () => {
    const onEnter = vi.fn();
    render(<Controlled onEnter={onEnter} />);
    const input = screen.getByLabelText("Phone number");
    expect(input).not.toHaveAttribute("aria-invalid");
    await userEvent.type(input, "+374{Enter}");
    expect(input).toHaveValue("+374");
    expect(onEnter).toHaveBeenCalledOnce();
  });

  it("a loading button says so and ignores clicks", () => {
    const onClick = vi.fn();
    render(<Button loading onClick={onClick}>Sign in</Button>);
    const button = screen.getByRole("button", { name: "Sign in" });
    expect(button).toHaveAttribute("aria-busy", "true");
    fireEvent.click(button);
    expect(onClick).not.toHaveBeenCalled();
  });

  it("chips report their state and the select reports its choice", async () => {
    const onChange = vi.fn();
    render(<>
      <ChipButton pressed>Pregnant</ChipButton>
      <Select id="sex" label="Sex" value="" onChange={onChange}
        options={[{ value: "", label: "Not specified" }, { value: "male", label: "Male" }]} />
    </>);
    expect(screen.getByRole("button", { name: "Pregnant" })).toHaveAttribute("aria-pressed", "true");
    await userEvent.selectOptions(screen.getByLabelText("Sex"), "male");
    expect(onChange).toHaveBeenCalledWith("male");
  });

  it("optional details stay closed until asked for", async () => {
    render(<Disclosure title="Patient details (optional)"><label>Age <input /></label></Disclosure>);
    expect(screen.getByLabelText("Age")).not.toBeVisible();
    await userEvent.click(screen.getByText("Patient details (optional)"));
    expect(screen.getByLabelText("Age")).toBeVisible();
  });
});
