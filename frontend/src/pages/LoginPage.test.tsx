import { screen } from "@testing-library/react";
import { renderUi as render } from "../test/render";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { vi } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import { LoginPage } from "./LoginPage";

function renderLogin() {
  return render(
    <MemoryRouter initialEntries={["/login"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/staff" element={<p>dashboard</p>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("LoginPage", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("signs in and redirects to the dashboard", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      access_token: "tok", token_type: "bearer", expires_in: 3600,
      user: { username: "dr.grigoryan", display_name: "Dr. G", role: "physician", staff_id: "D-01" },
    }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    renderLogin();
    await userEvent.type(screen.getByLabelText(/Username/), "dr.grigoryan");
    await userEvent.type(screen.getByLabelText(/Password/), "demo1234");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("dashboard")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/auth/login", expect.objectContaining({ method: "POST" }));
    expect(JSON.parse(sessionStorage.getItem("triage.session")!).user.staff_id).toBe("D-01");
  });

  it("shows the server's error on bad credentials", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "invalid username or password" }), { status: 401 })));
    renderLogin();
    await userEvent.type(screen.getByLabelText(/Username/), "x");
    await userEvent.type(screen.getByLabelText(/Password/), "y");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid username or password");
  });

  it("clears the last error when a demo account is picked", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "invalid username or password" }), { status: 401 })));
    renderLogin();
    await userEvent.type(screen.getByLabelText(/Username/), "x");
    await userEvent.type(screen.getByLabelText(/Password/), "y");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "nurse.hakobyan" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByLabelText(/Username/)).toHaveValue("nurse.hakobyan");
  });
});
