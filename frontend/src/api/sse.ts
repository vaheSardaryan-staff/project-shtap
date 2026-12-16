// SSE over fetch(): EventSource cannot send an Authorization header.

export interface SseMessage {
  event: string;
  data: string;
}

/** Incremental text/event-stream parser. */
export class SseParser {
  private buffer = "";
  private event = "message";
  private data: string[] = [];

  push(chunk: string): SseMessage[] {
    this.buffer += chunk;
    const out: SseMessage[] = [];
    let newline: number;
    while ((newline = this.buffer.search(/\r\n|\n|\r/)) >= 0) {
      const line = this.buffer.slice(0, newline);
      const sep = this.buffer.startsWith("\r\n", newline) ? 2 : 1;
      this.buffer = this.buffer.slice(newline + sep);
      if (line === "") {
        if (this.data.length > 0) out.push({ event: this.event, data: this.data.join("\n") });
        this.event = "message";
        this.data = [];
      } else if (!line.startsWith(":")) {
        const colon = line.indexOf(":");
        const field = colon < 0 ? line : line.slice(0, colon);
        const value = colon < 0 ? "" : line.slice(colon + 1).replace(/^ /, "");
        if (field === "event") this.event = value;
        else if (field === "data") this.data.push(value);
      }
    }
    return out;
  }
}

export type ConnectionState = "connecting" | "open" | "reconnecting" | "closed";

export interface StreamOptions {
  url: string;
  headers: () => Record<string, string>;
  onMessage: (msg: SseMessage) => void;
  onState: (state: ConnectionState) => void;
  onUnauthorized: () => void;
  /** Reconnect when nothing (not even a keep-alive) arrives for this long. */
  stallMs?: number;
}

/**
 * The server sends a keep-alive comment every 15 s. Three missed in a row means the connection is dead even if
 * the socket looks open (a laptop waking from sleep, a dropped Wi-Fi): reconnect instead of showing "Live".
 */
export const STALL_MS = 45_000;

/** Returns a function that closes the stream. */
export function openEventStream(opts: StreamOptions): () => void {
  const controller = new AbortController();
  const stallMs = opts.stallMs ?? STALL_MS;
  let attempt = 0;

  const run = async (): Promise<void> => {
    opts.onState("connecting");
    while (!controller.signal.aborted) {
      // One controller per connection: the watchdog drops this connection, closing the stream drops them all.
      const conn = new AbortController();
      const drop = () => conn.abort();
      controller.signal.addEventListener("abort", drop);
      let watchdog: ReturnType<typeof setTimeout> | undefined;
      const alive = () => {
        clearTimeout(watchdog);
        watchdog = setTimeout(drop, stallMs);
      };
      try {
        alive();   // also covers a server that never answers the request
        const res = await fetch(opts.url, {
          headers: { Accept: "text/event-stream", ...opts.headers() },
          signal: conn.signal,
        });
        if (res.status === 401) {
          opts.onUnauthorized();
          break;
        }
        if (!res.ok || !res.body) throw new Error(`stream failed: ${res.status}`);
        const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
        const parser = new SseParser();
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          alive();
          for (const msg of parser.push(value)) {
            if (msg.event === "ready") {
              attempt = 0;
              opts.onState("open");
            }
            opts.onMessage(msg);
          }
        }
      } catch {
        if (controller.signal.aborted) break;
      } finally {
        clearTimeout(watchdog);
        controller.signal.removeEventListener("abort", drop);
      }
      attempt += 1;
      // Said at once, not after the back-off: the list is no longer live from this moment.
      opts.onState("reconnecting");
      const delay = Math.min(30_000, 1000 * 2 ** Math.min(attempt, 5));
      await new Promise((r) => setTimeout(r, delay));
    }
    opts.onState("closed");
  };

  void run();
  return () => controller.abort();
}
