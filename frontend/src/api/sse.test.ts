import { SseParser } from "./sse";

describe("SseParser", () => {
  it("parses events split across chunks", () => {
    const p = new SseParser();
    expect(p.push("retry: 3000\nevent: ready\ndata: {}\n\nevent: al")).toEqual([{ event: "ready", data: "{}" }]);
    expect(p.push('ert\ndata: {"a":1}\n')).toEqual([]);
    expect(p.push("\n")).toEqual([{ event: "alert", data: '{"a":1}' }]);
  });

  it("ignores comments (heartbeats) and joins multi-line data", () => {
    const p = new SseParser();
    expect(p.push(": keep-alive\n\ndata: a\ndata: b\n\n")).toEqual([{ event: "message", data: "a\nb" }]);
  });

  it("handles CRLF line endings", () => {
    expect(new SseParser().push("event: x\r\ndata: 1\r\n\r\n")).toEqual([{ event: "x", data: "1" }]);
  });
});
