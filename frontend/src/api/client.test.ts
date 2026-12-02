import { errorFromResponse } from "./client";

const json = (status: number, body: unknown, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });

describe("errorFromResponse", () => {
  it("names the invalid field of a 422", async () => {
    const err = await errorFromResponse(json(422, { detail: [{ loc: ["body", "patient", "age_years"], msg: "must be ≤ 120" }] }));
    expect(err.status).toBe(422);
    expect(err.message).toBe("Age: must be ≤ 120");
  });

  it("capitalises string details", async () => {
    expect((await errorFromResponse(json(401, { detail: "invalid username or password" }))).message)
      .toBe("Invalid username or password");
  });

  it("explains rate limiting and keeps Retry-After", async () => {
    const err = await errorFromResponse(json(429, { detail: "too many requests" }, { "Retry-After": "12" }));
    expect(err.message).toMatch(/too many requests/i);
    expect(err.retryAfter).toBe(12);
  });
});
