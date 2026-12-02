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
}

/** Returns a function that closes the stream. */
export function openEventStream(opts: StreamOptions): () => void {
  const controller = new AbortController();
  let attempt = 0;

  const run = async (): Promise<void> => {
    while (!controller.signal.aborted) {
      opts.onState(attempt === 0 ? "connecting" : "reconnecting");
      try {
        const res = await fetch(opts.url, {
          headers: { Accept: "text/event-stream", ...opts.headers() },
          signal: controller.signal,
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
      }
      attempt += 1;
      const delay = Math.min(30_000, 1000 * 2 ** Math.min(attempt, 5));
      await new Promise((r) => setTimeout(r, delay));
    }
    opts.onState("closed");
  };

  void run();
  return () => controller.abort();
}
