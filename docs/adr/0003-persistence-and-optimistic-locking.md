# ADR-0003: SQLAlchemy async, SQLite / PostgreSQL, optimistic locking

**Context.** v1 kept bookings and alerts in memory, so a restart lost every pending CRITICAL alert. The alert aggregate is modified concurrently by the dispatcher task, the escalation watchdog and HTTP acknowledgements.

**Decision.**
* SQLAlchemy 2.0 async ORM. SQLite (WAL, busy timeout, FK enforcement) for development and tests; PostgreSQL (asyncpg) for deployment. The same code runs on both.
* The database is the source of truth. The in-memory priority queue is only a dispatch schedule, rebuilt from `QUEUED`/`UNASSIGNED` rows at start-up.
* **Optimistic concurrency** on alerts: a `version` column; `UPDATE … WHERE version = :loaded`; on conflict, reload and re-apply.
* The full explainable assessment is stored as JSON with the booking, for clinical audit.
* **An intercepted booking and its alert are committed in one transaction** (with their audit entries); the alert is queued only after the commit. Recovery therefore covers both crash points: before the commit nothing exists, and after it the `QUEUED` alert is re-dispatched on start-up (`TestBookingAlertAtomicity`). An earlier version used three transactions, so a crash between them could leave a booking that told the patient staff had been alerted, with no alert. A transactional outbox would be the next step if alerts went to an external broker.

**Alternatives rejected.**
* *Pessimistic locking (`SELECT … FOR UPDATE`)*: not supported by SQLite, and it would hold locks while notification channels (network calls) run.
* *A per-alert `asyncio.Lock`*: correct only within one process.
* *Event sourcing*: the append-only `alert_events` and `audit_log` tables give most of the audit benefit without the complexity.

**Consequences.** + Restarts lose nothing (tested: `test_queued_alerts_survive_restart`). + The ack-vs-dispatch race is tested deterministically. − Retries under heavy contention (bounded to 5). − Tests must use a file-based SQLite: an in-memory DB shares one connection, so concurrent sessions roll back each other's writes. This was found and documented during development.
