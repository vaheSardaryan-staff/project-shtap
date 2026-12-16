# ADR-0004: Server-Sent Events for live staff updates

**Context.** The v1 dashboard polled `/alerts` every 3 s: up to 3 s of latency on a CRITICAL alert, and load that grows with the number of open screens.

**Decision.** `GET /api/v1/events` streams `alert`, `staff` and `resync` events (`text/event-stream`). An in-process `EventBus` gives each subscriber a bounded queue. A slow client loses old events and receives `resync`, and then reloads the REST snapshot. Clients read the stream with `fetch()`, so the JWT goes in the `Authorization` header.

**Alternatives rejected.**
* *WebSockets*: bidirectional is not needed (actions are ordinary REST calls). They need a separate auth handshake and are more often blocked by proxies.
* *Native EventSource*: it cannot send headers, so the token would have to go in the URL, where it leaks into logs.
* *Polling*: latency and load.

**Consequences.** + Alerts appear well under a second after the booking, even under load (verified end to end by `scripts/load_test.py`; figures in REPORT §6.7). + Automatic reconnect with back-off, a 45 s watchdog that drops a half-dead connection (no keep-alive for three 15 s periods), a snapshot resync, and the snapshot reloaded every 30 s while the stream is down. − The bus is per-process: with several replicas it is replaced by Redis pub/sub or PostgreSQL `LISTEN/NOTIFY` behind the same interface.
