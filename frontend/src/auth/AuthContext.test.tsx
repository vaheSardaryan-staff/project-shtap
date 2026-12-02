import { render } from "@testing-library/react";
import { useEffect } from "react";
import { authHeader } from "../api/client";
import { AuthProvider } from "./AuthContext";

describe("AuthProvider", () => {
  it("gives the token to API calls made in a child's first effect (page reload)", () => {
    sessionStorage.setItem("triage.session", JSON.stringify({
      token: "tok-123", expiresAt: Date.now() + 60_000,
      user: { username: "dr.g", display_name: "Dr. G", role: "physician", staff_id: "D-01" },
    }));
    let seen: Record<string, string> = {};
    function Child() {
      useEffect(() => { seen = authHeader(); }, []);
      return null;
    }
    render(<AuthProvider><Child /></AuthProvider>);
    expect(seen).toEqual({ Authorization: "Bearer tok-123" });
  });

  it("ignores an expired stored session", () => {
    sessionStorage.setItem("triage.session", JSON.stringify({
      token: "old", expiresAt: Date.now() - 1, user: { username: "x", display_name: "x", role: "nurse", staff_id: null },
    }));
    let seen: Record<string, string> = { x: "y" };
    function Child() {
      useEffect(() => { seen = authHeader(); }, []);
      return null;
    }
    render(<AuthProvider><Child /></AuthProvider>);
    expect(seen).toEqual({});
  });
});
