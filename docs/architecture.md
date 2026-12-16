# Architecture

## 1. Goals and quality attributes

| Attribute | What it means here | How it is achieved |
|---|---|---|
| **Patient safety** | An urgent case must never be under-prioritised because of a technical fault or an ambiguous sentence | Safety floors (rules only raise urgency), ambiguity resolved towards over-triage, nurse review for uncertain input, persisted alerts with escalation and retry |
| **Explainability** | A clinician can see why every level was chosen | Score breakdown per point, named rules with written rationales, SNOMED codes with evidence spans |
| **Separation of knowledge and code** | Clinicians change clinical content without changing Python | Ontology, lexicon and rules in versioned YAML, cross-validated at start-up |
| **Durability** | A restart loses no booking or alert | Database is the source of truth; the dispatch queue is rebuilt from it on start-up |
| **Security and privacy** | Only staff see patient data, and actions are attributable | JWT + roles, identity taken from the token, append-only audit log, no symptom text in logs or webhooks |
| **Testability** | The core runs without a web server or database | Domain and engine are pure Python; services depend on interfaces |

## 2. Layers and dependency rule

```mermaid
flowchart TB
  api["api/ (FastAPI routers, Pydantic DTOs, auth)"]
  orch["orchestration/ (use cases: booking, routing, alerting, accounts)"]
  engine["engine/ + nlp/ + knowledge/ (triage pipeline)"]
  domain["domain/ (dataclasses + repository ports)"]
  pers["persistence/ (SQLAlchemy repositories)"]
  api --> orch --> domain
  api --> engine --> domain
  orch --> engine
  pers -->|implements| domain
  container["container.py (composition root)"] -.wires.-> api & orch & pers
```

**Rule:** arrows point inwards. `domain/` imports nothing from FastAPI, Pydantic DTOs or SQLAlchemy. A test can run `BookingService` against any object that satisfies `BookingRepository`, which the tests do with real SQLite.

*v1 contrast:* the engine returned the HTTP response model, and booking/alert services imported `app/schemas.py`, so the core depended on the transport layer.

## 3. Triage pipeline

```mermaid
flowchart LR
  T[text] --> N[normalise<br/>NFC · case · Armenian marks · ё→е]
  N --> L[language ID<br/>script statistics;<br/>Latin text: English or<br/>romanized hy / ru?]
  N --> K[tokens + clauses]
  K --> TY[typo layer<br/>one edit towards a lexicon stem,<br/>kept only if a pattern then reads it]
  TY --> X[lexicon matchers<br/>phrase + proximity over stems]
  X --> NEG[negation<br/>pre / gap / post]
  X --> SEM[semantic fallback<br/>uncovered windows only<br/>polarity + stopword guards]
  NEG & SEM --> V[vitals · fever reconciliation]
  V --> TMP[temporality<br/>historical vs current]
  TMP --> M[modifiers<br/>severe · sudden · ongoing · radiating …]
  M --> F[(findings)]
  F --> I[inference<br/>weights · burden · rules · floors]
  I --> A[Assessment<br/>level · score · trace]
```

Spans found in the corrected text are mapped back to the words the patient typed; a corrected word is highlighted as *approximate*.

Design choices: [ADR-0001](adr/0001-rule-based-nlp-with-semantic-fallback.md).

## 4. Booking → alert → escalation (sequence)

```mermaid
sequenceDiagram
  autonumber
  participant P as Patient (browser)
  participant API as FastAPI
  participant B as BookingService
  participant T as TriageService (thread)
  participant R as PriorityRouter
  participant A as AlertService
  participant DB as Database
  participant Q as Dispatch queue
  participant D as Staff dashboard (SSE)

  P->>API: POST /bookings
  API->>B: request()
  B->>T: assess() in worker thread
  T-->>B: Assessment (P1, findings, rules)
  B->>R: decide()
  R-->>B: EMERGENCY_INTERCEPT, CRITICAL
  B->>A: prepare(alert)
  A-->>B: "queued" history event + audit entry
  B->>DB: repo.add(booking, alert, audit): ONE transaction<br/>booking, alert (QUEUED), history, audit
  B->>A: schedule(alert), only after the commit
  A-->>D: event: alert (QUEUED)
  A->>Q: enqueue (priority, seq)
  API-->>P: 201 INTERCEPTED_EMERGENCY + localised advice
  Q->>A: dispatcher picks most urgent
  A->>DB: UPDATE … WHERE version = n (DISPATCHED → D-01)
  A-->>D: event: alert (DISPATCHED)
  Note over A: watchdog every 5 s
  alt not acknowledged before deadline
    A->>DB: UPDATE … (ESCALATED → senior)
    A-->>D: event: alert (ESCALATED)
  else clinician acknowledges
    D->>API: POST /alerts/{id}/acknowledge (JWT)
    API->>A: acknowledge(staff_id from token)
    A->>DB: UPDATE … WHERE version = m (ACKNOWLEDGED) + audit
    A-->>D: event: alert (ACKNOWLEDGED)
  end
```

The booking, its alert and both audit entries are written in one transaction, so an intercepted booking can never exist without its alert. If the process dies after the commit but before `schedule()`, start-up recovery re-queues the alert, which is stored as `QUEUED` (`TestBookingAlertAtomicity`).

### Alert state machine

```mermaid
stateDiagram-v2
  [*] --> QUEUED: publish
  QUEUED --> DISPATCHED: responder found
  QUEUED --> UNASSIGNED: nobody on duty
  UNASSIGNED --> DISPATCHED: someone starts a shift / watchdog retry
  DISPATCHED --> ESCALATED: deadline passed
  ESCALATED --> ESCALATED: deadline passed again (next rank)
  DISPATCHED --> ACKNOWLEDGED: I'm handling this, or a first call
  ESCALATED --> ACKNOWLEDGED
  UNASSIGNED --> ACKNOWLEDGED
  QUEUED --> ACKNOWLEDGED
  ACKNOWLEDGED --> ACKNOWLEDGED: unanswered call (contact_attempt)
  ACKNOWLEDGED --> RESOLVED: outcome recorded
  DISPATCHED --> RESOLVED: outcome recorded at once (also acknowledges)
  RESOLVED --> [*]
```

Acknowledging stops escalation; resolving closes the loop with an outcome (NHS Wales 111 final-outcome categories) and refuses to close a request silently: "could not reach the patient" needs three logged calls and, when urgent, a note on what was done next.

### Concurrency

The dispatcher task, the watchdog task and HTTP acknowledgements can touch the same alert at the same time. Each change is a read-modify-write guarded by `alerts.version`:

```sql
UPDATE alerts SET …, version = version + 1 WHERE alert_id = :id AND version = :loaded_version
```

Zero rows updated means someone else changed the alert first. The service reloads and re-applies its change, or stops if the alert is already acknowledged. `test_dispatch_never_overwrites_a_concurrent_acknowledgement` reproduces this race deterministically. Why optimistic rather than pessimistic locking: [ADR-0003](adr/0003-persistence-and-optimistic-locking.md).

CPU-bound NLP (about 2 ms p50 per call; exact figures in [evaluation.md](evaluation.md) §6) runs in a worker thread (`asyncio.to_thread`), so the event loop keeps serving SSE streams and other requests.

## 5. Data model

```mermaid
erDiagram
  BOOKINGS ||--o| ALERTS : "may raise"
  ALERTS ||--|{ ALERT_EVENTS : "history"
  STAFF ||--o| USERS : "account"
  STAFF ||--o{ ALERTS : "assigned_to (by ID, no FK)"
  STAFF ||--o| TELEGRAM_LINKS : "Telegram chat"
  STAFF ||--o{ TELEGRAM_LINK_CODES : "one-time codes"
  BOOKINGS {
    string booking_id PK
    string patient_id
    string status
    string contact_name
    string contact_phone
    int triage_level
    json assessment "full explainable result"
    datetime created_at
  }
  ALERTS {
    string alert_id PK
    int priority
    string status
    string assigned_to
    int escalation_step
    datetime ack_deadline
    json details "findings, contact, patient's words"
    int version "optimistic lock"
  }
  ALERT_EVENTS {
    int id PK
    string alert_id FK
    string event
    datetime at
  }
  STAFF {
    string staff_id PK
    string role
    json languages
    bool on_duty
    int escalation_rank
  }
  USERS {
    string username PK
    string role
    string password_hash
    string staff_id FK
  }
  TELEGRAM_LINKS {
    string staff_id PK, FK
    string chat_id
    string display "Telegram name shown to the clinician"
    datetime linked_at
  }
  TELEGRAM_LINK_CODES {
    string code_hash PK "SHA-256 of the one-time code"
    string staff_id FK
    datetime expires_at
  }
  AUDIT_LOG {
    int id PK
    datetime at
    string actor
    string action
    string entity_id
  }
```

All timestamps are stored in UTC by a custom column type (`UTCDateTime`), because SQLite would otherwise return naive datetimes.

## 6. Security model

| Threat | Control |
|---|---|
| Unauthenticated access to patient data | All staff endpoints require a JWT (HS256, 8 h, issuer-checked). Public endpoints: triage, booking, request tracking by reference (stage only, no personal or clinical details), login, the knowledge base and `/health` |
| Impersonation (v1: `{"staff_id": "D-01"}` in the body) | The acknowledging clinician is taken **only** from the token. Extra body fields are rejected (422) |
| Privilege escalation | Role checks on the server (`require_roles`); the frontend guard is UX only. Clinicians may only change their own duty status |
| Password theft | scrypt (memory-hard, salted, parameters stored with the hash), constant-time comparison |
| User enumeration | Identical response and timing for unknown user and wrong password (dummy hash) |
| Abuse of public endpoints | Sliding-window rate limit per IP (429 + `Retry-After`); behind nginx, `X-Forwarded-For` is trusted only from the proxy hop, so a visitor cannot write their own address |
| XSS / clickjacking | Strict CSP, `X-Frame-Options: DENY`, `nosniff`; React escapes output; the token lives in `sessionStorage`, not in a cookie, so there is no CSRF surface |
| Insecure deployment | `TRIAGE_ENV=prod` refuses weak secrets, demo accounts and in-memory DBs |
| Repudiation | Append-only audit log of logins, bookings, alert lifecycle and duty changes |
| Data leakage | Logs contain IDs, SNOMED codes and levels, never symptom text. Webhooks carry no free text |

## 7. Frontend

* **Pages**: landing page with the symptom checker (public, UI in hy/ru/en, including errors, labels and the 404 page; `<html lang>` and the tab title follow each page), *Check my request* (public: a request's stages by its reference), login, staff dashboard, knowledge-base explorer, audit log (admin).
* **State**: React state and context. The only global state is the session. The dashboard keeps a `Map<alert_id, Alert>`, loaded from a REST snapshot and then merged with SSE events. After every reconnect or `resync` hint it reloads the snapshot, so no update missed while offline is lost.
* **SSE over fetch()**: `EventSource` cannot send an `Authorization` header, and a token in the URL would leak into logs. `api/sse.ts` is a small spec-compliant stream parser with exponential back-off and a 45 s watchdog (three missed 15 s keep-alives mean a dead connection, so it reconnects). While the stream is down, the dashboard reloads the REST snapshot every 30 s, so a blocked `/events` still shows the queue.
* **Failure states**: an error boundary shows the emergency numbers and a reload button if a page crashes; the dashboard shows a loading state until the first list arrives and says when the live connection is down; the patient page cannot send a booking twice and asks for a new check when the text or a detail changed after the last one.
* **Typed contract**: `api/types.ts` mirrors the Pydantic DTOs. TypeScript runs in `strict` mode with `noUncheckedIndexedAccess`.
* **Design system**: [Material Plus](https://github.com/jooy2/material-plus-ui), a Material Design 3 component library built on Base UI, for the staff screens and dialogs; the public forms use our own native controls (`components/form.tsx`: the label above each field, help and errors read with it). One brand layer (`brand.css`) styles both, light and dark: brand blue `#2563EB` for actions and links, red kept for urgency (the emergency bar pinned with the header, P1), Montserrat headings over Inter text, with every text/background pair checked for WCAG AA. Material 3 has four colour roles, so the five triage levels use our own checked palette in `app.css`. Tabler icons and self-hosted fonts (Montserrat, Inter, Noto Sans Armenian) mean no CDN is needed and the CSP stays strict. Routing uses React Router 7.
* **Accessibility**: semantic landmarks, labelled controls, `aria-live` for results and connection state, visible focus, `prefers-reduced-motion`, dark mode.

## 8. Deployment

`Dockerfile` is multi-stage: Node builds the SPA, then a slim Python image serves the API and the static files as a non-root user, with a health check. `docker-compose.yml` adds PostgreSQL. CI (`.github/workflows/ci.yml`) runs the following on every push to `main` and every pull request: ruff, mypy, pytest with a 90% branch-coverage gate, the evaluation report, ESLint, `tsc`, Vitest, the frontend build, the Playwright browser tests (106), the load test and the Docker build. Python packages come from `constraints.txt`, the same versions the image installs, and the actions are pinned to commit SHAs.

**Public demo.** https://shtap.doq.am runs as one Docker container on an OVH VPS behind nginx with a Let's Encrypt certificate; DNS is a Cloudflare A record in *DNS only* mode. `make deploy` (`deploy/ovh/deploy.sh`) rsyncs the source without `.git`, `.env*` or databases, builds the image on the server and replaces the container, keeping the previous image as `shtap:previous` and starting it again if the new one fails its health check. The container listens on `127.0.0.1` only, the SQLite database lives in the `shtap-data` volume, and the JWT secret is generated on the server. The nginx site (`deploy/ovh/nginx-shtap.conf`, unbuffered SSE) and the certificate are installed only if missing, and the script ends with a `/health` check over HTTPS. The site runs in demo mode on purpose, with the public demo accounts, so the jury can sign in; a real deployment would set `TRIAGE_ENV=prod` and use PostgreSQL. Details: [HOW_IT_WORKS.md §16](HOW_IT_WORKS.md#public-demo-deployment-ovh).

**Scaling path.** Everything is stateless except three in-process components, each behind an interface: the event bus (→ Redis pub/sub / PostgreSQL LISTEN/NOTIFY), the rate limiter (→ Redis) and the dispatch queue (→ `SELECT … FOR UPDATE SKIP LOCKED` worker on PostgreSQL).
