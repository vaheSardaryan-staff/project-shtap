import { afterEach, vi } from "vitest";
import { openEventStream, SseParser, type ConnectionState } from "./sse";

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

/** A stream that says "ready", then stays open (sending what `push` is given) until the request is aborted. */
function fakeServer() {
  const pushers: ((text: string) => void)[] = [];
  const fetchMock = vi.fn((_url: string, init: RequestInit) => {
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        const encode = (text: string) => controller.enqueue(new TextEncoder().encode(text));
        pushers.push(encode);
        encode("event: ready\ndata: {}\n\n");
        init.signal?.addEventListener("abort", () => controller.error(new DOMException("aborted", "AbortError")));
      },
    });
    return Promise.resolve({ status: 200, ok: true, body: stream } as unknown as Response);
  });
  return { fetchMock, push: (text: string) => pushers.at(-1)?.(text) };
}

describe("openEventStream", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("reconnects when nothing, not even a keep-alive, arrives in time (a half-dead connection after sleep)", async () => {
    vi.useFakeTimers();
    const { fetchMock } = fakeServer();
    vi.stubGlobal("fetch", fetchMock);
    const states: ConnectionState[] = [];
    const close = openEventStream({ url: "/events", headers: () => ({}), onMessage: () => undefined,
      onState: (s) => states.push(s), onUnauthorized: () => undefined, stallMs: 1000 });
    await vi.waitFor(() => expect(states.at(-1)).toBe("open"));
    await vi.advanceTimersByTimeAsync(1000);
    expect(states.at(-1)).toBe("reconnecting");                    // said at once, not after the back-off
    await vi.advanceTimersByTimeAsync(2000);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    await vi.waitFor(() => expect(states.at(-1)).toBe("open"));
    close();
  });

  it("keep-alives hold the connection open", async () => {
    vi.useFakeTimers();
    const { fetchMock, push } = fakeServer();
    vi.stubGlobal("fetch", fetchMock);
    const states: ConnectionState[] = [];
    const close = openEventStream({ url: "/events", headers: () => ({}), onMessage: () => undefined,
      onState: (s) => states.push(s), onUnauthorized: () => undefined, stallMs: 1000 });
    await vi.waitFor(() => expect(states.at(-1)).toBe("open"));
    for (let i = 0; i < 5; i++) {
      await vi.advanceTimersByTimeAsync(600);
      push(": keep-alive\n\n");
    }
    expect(states).toEqual(["connecting", "open"]);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    close();
  });
});
