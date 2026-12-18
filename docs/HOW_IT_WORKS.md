# Shtap: How Everything Works

A complete guide to the codebase: what every part does, how the parts talk to each other, and why each design choice was made. Read it top to bottom once. After that, use the table of contents to jump to a part.

> **Shtap** (Armenian **շտապ**, "urgent", as in *շտապ օգնություն*, ambulance) reads symptoms written in Armenian, Russian or English, maps them to **SNOMED CT** medical codes, calculates an explainable **priority from P1 to P5**, and, when a case is urgent, **stops the appointment booking and alerts the doctor on duty** in real time.

---

## Contents

1. [What the project does (mapped to the assignment)](#1-what-the-project-does)
2. [Running and demoing it](#2-running-and-demoing-it)
3. [The big picture: architecture](#3-the-big-picture-architecture)
4. [Repository map: every file](#4-repository-map-every-file)
5. [One request, start to finish (worked example with real numbers)](#5-one-request-start-to-finish)
6. [Knowledge layer: SNOMED CT, lexicon, rules](#6-knowledge-layer)
7. [NLP pipeline: from text to findings](#7-nlp-pipeline)
8. [Inference engine: from findings to priority](#8-inference-engine)
9. [Orchestration: routing, booking, alerts, escalation](#9-orchestration)
10. [Persistence: database and concurrency](#10-persistence)
11. [HTTP API](#11-http-api)
12. [Security model](#12-security-model)
13. [Configuration](#13-configuration)
14. [Frontend (React)](#14-frontend)
15. [Testing and evaluation](#15-testing-and-evaluation)
16. [Tooling: Makefile, CI, Docker](#16-tooling)
17. [Known limitations](#17-known-limitations)
18. [Glossary](#18-glossary)
19. [References](#19-references)

---

## 1. What the project does

### The story in one paragraph

A patient opens the clinic website and describes their symptoms in their own words, in any of three languages. Before any appointment is booked, Shtap:

1. understands the text: it finds the symptoms, notices "no" and "not", and notices past history ("last year");
2. maps each symptom to an official SNOMED CT code;
3. applies clinical rules (symptom combinations plus age, pregnancy, comorbidities) to calculate a priority;
4. decides what to do with the booking. A runny nose gets a routine slot. A stroke **stops the booking**, tells the patient to call an ambulance, and pushes a CRITICAL alert to the on-duty doctor's screen, well under a second later even under load (`scripts/load_test.py`). If nobody acknowledges the alert, it **escalates** to a more senior doctor.

### Assignment checklist

| Assignment requirement | Where it lives |
|---|---|
| NLP over Armenian, Russian, English symptom text | `app/nlp/` (normaliser, language ID, romanized-input reader, tokenizer, typo layer, extractor, negation, temporality) |
| Structured medical taxonomy: **SNOMED CT** | `app/knowledge/data/snomed_ct_subset.yaml` (83 concepts + 7 comorbidities), verified against the International Edition by `scripts/snomed_sync.py`, with its IS-A hierarchy in `snomed_ct_hierarchy.yaml`; validated by `app/knowledge/ontology.py` (§6.1) |
| Custom **rule inference tables** over symptom combinations and **demographics** | `app/knowledge/data/inference_rules.yaml` (102 rules; conditions may use SNOMED CT subsumption, `<< sctid \|term\|`), executed by `app/engine/inference.py` |
| Clinical risk priority output | P1–P5, score 0–100, max wait, flags, full score breakdown (`app/engine/triage_service.py`) |
| Priority router that **intercepts the booking loop** | `app/orchestration/router.py` + `app/orchestration/booking.py` |
| **Alerts on-duty staff via high-priority notification queues** | `app/orchestration/notifications.py` (priority queue, escalation), live dashboard via SSE |
| FastAPI backend | `app/main.py`, `app/api/` |
| Lightweight **HuggingFace transformers** *or* **fine-tuned regex-semantic classifiers** | **Both.** Regex-semantic by default (`app/nlp/extractor.py`), with its fuzzy threshold tuned on development data by `scripts/tune.py` (`docs/tuning.md`). HuggingFace `paraphrase-multilingual-MiniLM-L12-v2` as an int8 ONNX model (no PyTorch), selectable and deployable in Docker (`app/nlp/semantic.py`, §7.6). Both are tested, tuned and evaluated |
| Comprehensive **cross-lingual test suite** | `tests/test_cross_lingual.py` (every vignette in all 3 languages + invariance) and `tests/test_romanized.py` (Armenian and Russian typed in Latin letters), plus about 860 other backend, browser and frontend tests (1,670 in total, §15) |

### Numbers

| | |
|---|---|
| Backend code | ~6,600 lines of Python in `app/` |
| Knowledge base | 83 SNOMED CT concepts (verified against the 2026-07-01 International Edition; 301-concept IS-A hierarchy), 102 rules, 1,310 lexicon matchers, 30 morphological stems |
| Frontend | ~4,900 lines of TypeScript/React (without tests) |
| Tests | 1,681 backend (pytest) + 106 browser (Playwright E2E) + 79 frontend unit (Vitest), plus a load test, the evaluation and the threshold tuning; branch coverage 96.5% |
| Held-out agreement | **61/75** inputs agree with reference levels assigned by the authors in the blind run (25 vignettes × 3 languages; 95% CI 66.7–94.7% by vignette bootstrap); 35/36 reference-urgent inputs flagged P1/P2 (v1: 32/75). 63/75 after two disclosed fixes (not blind; REPORT §6.9). Not clean evidence of generalisation: 16 lexicon patterns match held-out wording (`docs/evaluation.md` Setup); the external blind benchmark is the figure for that (§15) |
| Speed | Triage call about 2 ms p50, 6 ms p95 (single thread, Apple M5, no HTTP/DB; the CLI demo shows ~6 ms because it includes first-call overhead). HTTP: ~290–330 requests/s on one process with SQLite. Booking → alert on dashboard: p50 ≈ 0.13 s, p95 ≈ 0.65–0.8 s under that load. Exact figures of the last run: `docs/evaluation.md` §6 and `scripts/load_test.py` |

---

## 2. Running and demoing it

```bash
make install     # Python venv + npm packages (once)
make run         # builds the React app, then serves everything at http://localhost:8000
```

| URL | What |
|---|---|
| `http://localhost:8000` | Symptom checker (public, patients) |
| `http://localhost:8000/staff` | Staff dashboard (sign in as `dr.grigoryan` / `demo1234`) |
| `http://localhost:8000/knowledge` | Knowledge-base browser |
| `http://localhost:8000/audit` | Audit log (sign in as `admin` / `demo1234`) |
| `http://localhost:8000/docs` | Interactive API documentation (Swagger) |

**30-second demo:**
1. Open `/staff` in one tab and sign in as `dr.grigoryan`.
2. In another tab, open `/`, click **Possible stroke**, then **Request appointment**.
3. The red alert appears on the doctor's tab immediately. Click **I'm handling this**.

Other commands: `make dev` (hot reload on :5173), `make check` (fast checks), `make check-all` (everything including browser and load tests), `make evaluate`, `make compose` (Docker with PostgreSQL), `make install-ml` (HuggingFace), `make deploy` (the public demo server, §16).

A public demo runs at **https://shtap.doq.am** (same pages and demo accounts as above; see [Public demo deployment](#public-demo-deployment-ovh)).

CLI without a server:
```bash
.venv/bin/python -m scripts.demo "Бабушка упала и не дышит"
```

> If you change the database schema (or pull a version that did), delete the old local DB: `rm -f triage.db triage.db-shm triage.db-wal`. The schema is created with `create_all`, which doesn't migrate existing tables (see [Limitations](#17-known-limitations)).

---

## 3. The big picture: architecture

### Containers

```mermaid
flowchart LR
  subgraph Browser
    P["Symptom checker<br/>(public, no login)"]
    S["Staff dashboard<br/>(JWT login)"]
  end
  subgraph Server["FastAPI process (uvicorn)"]
    API["api/ routers + DTOs + auth"]
    ORCH["orchestration/<br/>booking · router · alerts · accounts · event bus"]
    ENG["engine/<br/>triage service · inference"]
    NLP["nlp/<br/>normalise · language · romanized · typo fixes · extract · negation · temporality · semantic"]
    KB[("knowledge/data/*.yaml<br/>SNOMED CT · lexicon · rules")]
    PERS["persistence/<br/>SQLAlchemy repositories"]
  end
  DB[("SQLite (dev)<br/>PostgreSQL (Docker)")]
  P -- "REST" --> API
  S -- "REST + SSE stream" --> API
  API --> ORCH --> ENG --> NLP --> KB
  API --> ENG
  ORCH --> PERS --> DB
```

### Layers and the dependency rule

```
api/            HTTP: routers, Pydantic DTOs, authentication, SSE
  ↓
orchestration/  use cases: book, route, alert, escalate, authenticate
  ↓
engine/ nlp/ knowledge/   the triage pipeline (pure Python, no I/O)
  ↓
domain/         plain dataclasses + repository interfaces ("ports")
  ↑
persistence/    implements the ports with SQLAlchemy
```

**The rule:** dependencies point *inwards*. `domain/` imports nothing from FastAPI, Pydantic DTOs or SQLAlchemy. `orchestration/` only knows the repository *interfaces* (`domain/ports.py`), never the SQL classes. Exactly one file, `app/container.py` (the **composition root**), chooses the concrete classes and wires them together.

**Why:** the core can be tested without a web server or a database. The CLI and the evaluation script reuse the engine directly, and the storage could be swapped without touching business logic. This is *dependency inversion* (the D in SOLID); see [ADR-0002](adr/0002-layered-architecture-with-ports.md).

### Concurrency model

* One **asyncio event loop** serves HTTP requests, SSE streams, the alert **dispatcher** task and the escalation **watchdog** task.
* The NLP work is CPU-bound (about 2 ms p50 per call), so it runs in a **worker thread** (`asyncio.to_thread`) and never blocks the loop.
* Database access is **async** (SQLAlchemy 2 + aiosqlite / asyncpg).
* Alerts are changed by three concurrent actors (dispatcher, watchdog, HTTP acknowledgements). This is made safe by **optimistic locking** (§10).

---

## 4. Repository map: every file

### Backend: `app/`

| File | What it does |
|---|---|
| `main.py` | App factory `create_app()`: validates settings, builds services, lifespan (start/stop), middleware, CORS, routers, `/health` (with DB probe), serves the built React app with SPA fallback |
| `container.py` | **Composition root.** `build_services()` creates every concrete object; `start_services()` creates the schema, seeds demo users, starts the alert service |
| **`core/`** | |
| `core/config.py` | `Settings` dataclass, everything from env vars (`TRIAGE_*`). `validate()` refuses unsafe prod configs |
| `core/security.py` | scrypt password hashing, JWT create/decode (HS256), dummy hash against user enumeration |
| `core/ratelimit.py` | Sliding-window rate limiter (per IP + path) for public endpoints |
| `core/middleware.py` | Plain ASGI middleware: request IDs, access log, security headers, Content-Security-Policy |
| `core/logsafety.py` | Log hygiene: the HTTP client's per-request lines are off and a filter on every handler masks anything shaped like a bot token, so the Telegram token never reaches a log line |
| **`domain/`** | |
| `domain/triage.py` | `TriageInput`, `PatientInfo`, `Assessment` (the full explainable result) and its parts |
| `domain/booking.py` | `Booking`, `BookingStatus`, `RouteAction`, `RoutingDecision`, `Appointment` |
| `domain/alerts.py` | `Alert` aggregate, `AlertPriority` (CRITICAL/HIGH/NORMAL), `AlertStatus`, `AlertEvent` history, `version` for locking |
| `domain/staff.py` | `StaffMember`, `User`, `UserRole`, `AuditEvent` |
| `domain/ports.py` | Repository **interfaces** (`Protocol`s) + `ConcurrencyError` |
| **`knowledge/`** | |
| `knowledge/__init__.py` | `load_knowledge_base()` loads and cross-validates the 3 YAML files; cached singleton |
| `knowledge/ontology.py` | SNOMED CT subset, **Verhoeff check-digit** validation of every SCTID, lookups by key or code, **IS-A hierarchy**: `is_a`, `ancestors`, `parents`, ECL `expand("<< sctid \|term\|")` |
| `knowledge/lexicon.py` | Compiles `lexicon.yaml` into regex matchers (phrase + proximity), modifiers, negation, temporality, demographics, stopwords |
| `knowledge/rules.py` | Typed model of `inference_rules.yaml`: levels, weights, conditions, effects; strict validation |
| `knowledge/data/snomed_ct_subset.yaml` | 83 concepts (SCTID, FSN, body system, hy/ru/en terms) + 7 comorbidities |
| `knowledge/data/snomed_ct_hierarchy.yaml` | Generated by `scripts/snomed_sync.py`: release FSN, direct parents and all ancestors of each concept (2026-07-01 International Edition) |
| `knowledge/data/lexicon.yaml` | How each concept is *said* in 3 languages: stems, matchers, exemplars, modifiers, negation, temporality, demographics, vitals |
| `knowledge/data/inference_rules.yaml` | Levels, acuity weights, modifier adjustments, scoring constants, 102 rules with rationales |
| **`nlp/`** | |
| `nlp/normalizer.py` | Unicode NFC, lower-case, Armenian in-word marks, punctuation mapping, ё→е |
| `nlp/language.py` | Script-based language identification (Armenian / Cyrillic / Latin), mixed-language flag |
| `nlp/romanized.py` | Armenian and Russian typed in Latin letters: transliteration, a lexicon widened for spelling variants, and the choice between English / Armenian / Russian readings |
| `nlp/tokenizer.py` | Offset-preserving tokenizer, clause and sentence boundaries |
| `nlp/spelling.py` | **Typo layer** (lexicon 2.6): one-edit corrections of a word towards the stems of the extractor's own patterns (§7.3a) |
| `nlp/extractor.py` | **The core extractor**: typo fixes → matchers → mentions → negation → semantic fallback → vitals → temporality → findings → modifiers → demographics; spans mapped back to the words typed |
| `nlp/negation.py` | NegEx-style negation in 3 languages (pre / gap / post scopes, pseudo-negations, terminators) |
| `nlp/semantic.py` | Fuzzy fallback: char-n-gram TF-IDF (default) or HuggingFace MiniLM sentence embeddings (int8 ONNX, ONNX Runtime); tuned thresholds; stopword and polarity guards |
| **`engine/`** | |
| `engine/triage_service.py` | The **use case**: text → Assessment. Merges request and text demographics, confidence, human-review policy, localised advice |
| `engine/inference.py` | **Scoring + rules**: weights, modifiers, burden, capped context adds, safety floors |
| `engine/messages.py` | Localised level labels and patient advice (hy/ru/en) |
| **`orchestration/`** | |
| `orchestration/router.py` | Routing policy table: level → action, intercept?, alert priority |
| `orchestration/booking.py` | `BookingService`: triage → route → book or intercept → create alert; alert `details` |
| `orchestration/notifications.py` | `AlertService`: priority queue, dispatcher, watchdog, escalation, retry of unassigned, optimistic read-modify-write; notification channels |
| `orchestration/staff.py` | `select_responder()` (escalation chain logic) + demo roster |
| `orchestration/events.py` | In-process `EventBus` for live updates (bounded queues, resync on overflow) |
| `orchestration/telegram.py` | **Connect Telegram**: `TelegramBot` (Bot API calls, errors without the token), `TelegramLinks` (one-time link codes, redeeming `/start <code>`, `/stop`, where to page a clinician), `TelegramPoller` (long polling for the bot's messages) |
| `orchestration/accounts.py` | Authentication (timing-safe) and demo seeding |
| **`persistence/`** | |
| `persistence/db.py` | SQLAlchemy models (8 tables, including the Telegram links and their hashed one-time codes), `UTCDateTime` type, `Database` (engine, sessions, SQLite pragmas) |
| `persistence/repositories.py` | SQL implementations of the ports; maps rows ↔ domain objects |
| **`api/`** | |
| `api/schemas.py` | **The only Pydantic models**: request validation + response DTOs (`from_attributes` / `from_domain`) |
| `api/deps.py` | FastAPI dependencies: services, `current_user`, `require_roles`, `staff_only`, `admin_only`, `public_rate_limit` |
| `api/routers/*.py` | One router per resource: `triage`, `bookings`, `alerts`, `staff`, `auth`, `events` (SSE), `knowledge`, `telegram` (connect / disconnect your own Telegram), `ops` |

### Frontend: `frontend/src/`

| File | What it does |
|---|---|
| `main.tsx` | Entry: fonts (Montserrat, Inter, Noto Sans Armenian), styles, saved colour scheme, `MPTooltipProvider`, `MPSnackbarProvider` (toasts), router, `AuthProvider` |
| `App.tsx` | Routes: `/`, `/login`, `/staff`, `/knowledge`, `/audit`, 404 (in the visitor's language), inside two error boundaries |
| `components/ErrorBoundary.tsx` | A crash in a page or in the header shows a short explanation, the emergency numbers and a reload button instead of an empty page; moving to another page clears it |
| `hooks/usePageMeta.ts` | Per-page tab title and `<html lang>`, restored when the page closes |
| `theme/theme.ts` | Level and priority colour mapping, level texts |
| `theme/scheme.ts` | Light/dark toggle via Material Plus's `data-mp-scheme` attribute, remembered per browser |
| `app.css` | Imports Material Plus (plus the small button reset it expects); base source colour; five triage-level colours for both schemes; layout helpers |
| `brand.css` | Brand layer loaded after `app.css`: the Material Plus colour roles in the brand blue (`#2563EB`), Montserrat headings, the pinned emergency bar and header, the landing page (hero photograph, form card, sections, footer), the public form controls, the dashboard cards; light and dark; every text/background pair checked for WCAG AA |
| `components/ui.tsx` | `Tag` (read-only status label), `PageHead`, `usePhone()` |
| `components/form.tsx` | The public pages' own form controls: native `input`, `textarea`, `select` and `details` with the label above each field, help and error text read with the field, a solid button with a loading state, toggle chips |
| `components/TelegramConnect.tsx` | *Connect Telegram* on the dashboard: QR code and link to the clinic's bot, waits for *Start*, shows the linked Telegram name, *Disconnect* |
| `api/types.ts` | TypeScript mirror of the backend DTOs |
| `api/client.ts` | `fetch` wrapper: base URL, auth header, readable `ApiError`s |
| `api/sse.ts` | Server-Sent Events over `fetch` (spec parser, reconnect with back-off, and a 45 s watchdog that reconnects when not even a keep-alive arrives) |
| `auth/AuthContext.tsx` | Session in `sessionStorage`, login/logout, expiry, **synchronous** token for the client |
| `auth/RequireAuth.tsx` | Route guard (UX only; the server enforces permissions) |
| `hooks/useLiveAlerts.ts` | REST snapshot (at once, after every reconnect, and every 30 s while the stream is down) + live SSE merge for alerts and roster |
| `hooks/useDesktopAlerts.ts` | Opt-in sound and system notifications for critical and high alerts, with no patient details |
| `components/ResponsePanel.tsx` | Response times per priority for the last 24 h (`GET /alerts/metrics`) |
| `i18n/patient.ts` | Patient UI strings in hy/ru/en + example sentences, patient-detail and conflict texts |
| `i18n/landing.ts` | Landing-page strings in hy/ru/en (headline, steps, sample messages, urgency scale, section for clinics) |
| `i18n/track.ts` | "Check my request" strings in hy/ru/en (stage titles, headlines, clinician roles) |
| `components/Layout.tsx` | App shell: the emergency bar and header pinned together (the bar on every page except the staff work pages); the same header layout for everyone: logo, text links (visitors: the landing sections; staff: Alert queue, Audit log for admins, Knowledge base, Symptom checker), actions on the right (visitors: *Check my request*, *Staff sign in*; staff: server status, account menu), one menu button below 1024 px; footer with patient links, the emergency numbers and the theme toggle |
| `components/Landing.tsx` | Landing sections around the symptom form: numbered steps, sample messages as the engine reads them, the five urgency levels, a section for clinics, a closing note |
| `components/ResultCard.tsx` | Assessment result: verdict, booking outcome, advice, the patient details given and which of them a rule used, contradictions to check, findings, pipeline, reasoning |
| `components/HighlightedText.tsx` | The patient's own text with the understood words marked (present / negated / past / approximate) |
| `components/PipelineSteps.tsx` | Visual strip: Language → SNOMED CT → Rules → Priority → Routing |
| `components/ReasoningPanel.tsx` | Codes table, rules with rationales, score bar and breakdown |
| `components/FindingList.tsx` | Finding badges (present / negated / historical) with SNOMED tooltips |
| `components/AlertCard.tsx` | One alert, kept short: queue number, patient name and phone, what to do in a few words, their own words, findings, one status line, countdown ring (SVG), *I'm handling this* (+ optional note). Codes, patient ID, pathways and history sit under *Details* |
| `components/RosterPanel.tsx` | "Who gets alerts": the on-call chain as numbered steps, shift status, your own shift switch |
| `components/TrackRequest.tsx` | "Check my request": header button and dialog showing a request's stages by its reference |
| `components/Priority.tsx` | `LevelBadge` (P1–P5) and accessible `PriorityBadge` |
| `pages/*.tsx` | `SymptomCheckerPage`, `LoginPage`, `StaffDashboardPage`, `KnowledgePage`, `AuditPage` |
| `test/*`, `**/*.test.ts(x)` | Vitest setup, fixtures, unit tests |

### Other folders

| Path | What |
|---|---|
| `tests/` | Backend tests (unit, integration, HTTP, security, fuzz, highlights, romanized input, typo layer, a trigger for every rule, proxy headers, HuggingFace, threshold tuning, external benchmark) + `tests/e2e/` browser tests + `tests/data/` corpora (dev, held-out, romanized, adversarial, external) and the fuzzy-layer probes (`semantic_probes.yaml`) |
| `scripts/evaluate.py` | Accuracy report (dev + held-out corpora, baselines, CIs, robustness to one typo) → `docs/evaluation.md` |
| `scripts/tune.py` | Threshold sweep for each semantic backend on development data only → `docs/tuning.md` |
| `scripts/external_benchmark.py` | Runs the frozen external benchmark (45 published vignettes) → `docs/external-benchmark.md` |
| `scripts/external_sources.py` | Re-downloads the benchmark's public sources (Europe PMC appendix, two Zenodo datasets) and checks the data file against them |
| `scripts/snomed_sync.py` | Checks the SNOMED CT subset against the International Edition (FHIR terminology server) and writes `snomed_ct_hierarchy.yaml`; `--check` reports drift |
| `scripts/load_test.py` | Concurrency test: 550 requests + 10 live dashboards |
| `scripts/e2e_demo.py` | One-shot browser run of the demo flow |
| `scripts/screenshots.py` | Re-captures the eight README screenshots (`make screenshots`) |
| `scripts/manage_staff.py` | A clinic's team: add clinicians and administrators, change passwords, deactivate leavers |
| `scripts/telegram_setup.py` | Telegram paging setup: checks the bot, lists who pressed Start, sends a test page; never prints the token |
| `scripts/demo.py` | Command-line triage |
| `docs/` | This guide, architecture, ADRs, evaluation report, threshold-tuning report (`tuning.md`), project report (`REPORT.md`), defence guide, screenshots |
| `Dockerfile`, `docker-compose.yml` | Multi-stage image (Node build → Python runtime); API + PostgreSQL |
| `deploy/ovh/deploy.sh` | One-command deploy of the public demo to a VPS with Docker, nginx and certbot (§16) |
| `deploy/ovh/nginx-shtap.conf` | nginx site template: reverse proxy to the container, unbuffered SSE location |
| `.github/workflows/ci.yml` | CI: lint, types, tests, coverage gate, evaluation, frontend, E2E, load test, Docker build; then deploy to the public demo from `main`. Actions are pinned to commit SHAs |
| `.github/dependabot.yml` | Weekly update pull requests for the GitHub Actions, npm and pip dependencies (each must pass CI) |
| `Makefile` | Every command in one place (§16) |
| `pyproject.toml`, `requirements*.txt` | Python tool settings (pytest, coverage, ruff, mypy) and dependency lists (runtime, dev, optional HuggingFace) |
| `constraints.txt` | Exact versions of every Python package (the tested set), applied with `-c constraints.txt` by the Dockerfile, CI and `make install`. Refresh: `D=$(mktemp -d) && python3.13 -m venv "$D" && "$D/bin/pip" install -r requirements-dev.txt -r requirements-ml.txt playwright asyncpg && { grep '^#' constraints.txt; "$D/bin/pip" freeze; } > "$D/c.txt" && mv "$D/c.txt" constraints.txt && rm -rf "$D"`, then run the tests |
| `.env.example` | Template for the environment variables (§13) |
| `README.md`, `LICENSE` | Project overview with screenshots; MIT licence |

---

## 5. One request, start to finish

We follow one real Armenian message through the whole system. All numbers below are the system's actual output (`python -m scripts.demo ... --age 58 --comorbidity diabetes`).

> **Input:** «Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս, սառը քրտինք։ Ջերմություն չունեմ։»
> ("My chest hurts badly, it spreads to my left arm, cold sweat. I don't have a fever.")
> Patient: 58 years old, diabetic. Button: **Request appointment**.

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser
  participant R as POST /api/v1/bookings
  participant BS as BookingService
  participant TS as TriageService (worker thread)
  participant PR as PriorityRouter
  participant DB as Database
  participant AS as AlertService
  participant Q as Priority queue
  participant D as Doctor's dashboard (SSE)
  B->>R: JSON {patient_id, text, patient}
  R->>R: rate limit + Pydantic validation
  R->>BS: request(BookingInput)
  BS->>TS: assess() via asyncio.to_thread
  TS-->>BS: Assessment (P1, score 100, 2 findings, 4 rules)
  BS->>PR: decide()
  PR-->>BS: EMERGENCY_INTERCEPT, CRITICAL
  BS->>AS: prepare(alert)
  AS-->>BS: "queued" history event + alert.created audit entry
  BS->>DB: repo.add(booking, alert, audit): ONE transaction<br/>booking (+ full assessment JSON), alert (QUEUED), history, 2 audit rows
  BS->>AS: schedule(alert), only after the commit
  AS-->>D: SSE "alert" (QUEUED)
  AS->>Q: put (priority 0, seq)
  R-->>B: 201 INTERCEPTED_EMERGENCY + Armenian advice
  Q->>AS: dispatcher takes the most urgent
  AS->>DB: UPDATE ... WHERE version=n → DISPATCHED to D-01
  AS-->>D: SSE "alert" (DISPATCHED)
```

### Step by step

**1. Validation (`api/schemas.py`)**: `BookingRequest` checks that the text is 2–4000 characters, the patient ID matches `^[\w\-.]+$`, age is 0–120, comorbidities are from the known list, the phone number format is valid, and there are no unknown fields (`extra="forbid"`). Bad input → **422**.

**2. Normalisation (`nlp/normalizer.py`)** →
`կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս, սառը քրտինք. ջերմություն չունեմ.`
(The Armenian full stop `։` became `.`, and the text is lower-cased.)

**3. Language ID (`nlp/language.py`)** → `hy`, confidence 1.0 (all letters are Armenian script).

**4. Tokens and clauses (`nlp/tokenizer.py`)**: words and punctuation with character offsets. Commas and full stops become clause boundaries.

**5. Lexicon matching (`nlp/extractor.py`)**
* `chest_pain`: **proximity matcher** `{near: [CHEST, PAIN]}`. Stem `կուրծք\w*` and stem `ցավ\w*` occur within 4 tokens in the same clause → mention «կուրծքս ուժեղ ցավում».
* `sweating`: phrase `քրտինք\w*` → «քրտինք».
* `fever`: phrase `ջերմ(?:ությ|…)\w*` → «ջերմություն».

**6. Negation (`nlp/negation.py`)**: for *fever*, the **post-scope** sees «չունեմ» ("I don't have") right after it → **negated**. Chest pain and sweating are not negated.

**7. Modifiers**: «ուժեղ» (strong) → `severe` attaches to chest pain (nearest finding, same clause). «տալիս է ձախ ձեռքիս» (spreads to my left arm) → `radiating`, which is sentence-scoped and only allowed on chest/abdominal/back/flank pain.

**8. Findings**:

| | SCTID | Concept | Evidence | Modifiers |
|---|---|---|---|---|
| + | 29857009 | Chest pain (finding) | «կուրծքս ուժեղ ցավում» | radiating, severe |
| + | 52613005 | Excessive sweating (finding) | «քրտինք» | |
| − | 386661006 | Fever (finding) | negated by «չունեմ» | |

**9. Inference (`engine/inference.py`)**: the real score breakdown:

| Component | Reference | Points | Why |
|---|---|---:|---|
| finding | chest_pain | +60.0 | acuity weight of chest pain |
| modifier | chest_pain:radiating | +6.0 | |
| modifier | chest_pain:severe | +14.0 | → chest pain finding score = 80 (the **dominant** finding) |
| finding | sweating | +24.0 | |
| burden | multi_symptom | +3.6 | 0.15 × 24 (other findings), cap 15 |
| rule | CARDIO_ACS_SUSPECTED | +12.0 | chest pain + sweating (floor P2) |
| rule | CARDIO_RADIATING_CHEST_PAIN | +8.0 | radiating (floor P2) |
| rule | CARDIO_CHEST_PAIN_COMORBID | +6.0 | diabetic (floor P2; "demographic" budget) |
| rule | CARDIO_CHEST_PAIN_ADULT | 0 | age ≥ 35 (floor P2 only) |

80 + 3.6 + 26 = 109.6 → clamped to **100** → ≥ 85 → **P1 IMMEDIATE**. Flag: `ACS_PATHWAY`.

**10. Review policy**: all findings came from the lexicon (confidence 0.95 ≥ 0.75), so the prototype does **not** trigger its low-confidence review flag in this example.

**11. Routing (`orchestration/router.py`)**: P1 → `EMERGENCY_INTERCEPT`, booking intercepted, alert priority **CRITICAL**.

**12. Booking (`orchestration/booking.py`)**: status `INTERCEPTED_EMERGENCY`, no appointment slot. The message is in Armenian: «Հնարավոր է կյանքին սպառնացող վիճակ։ Անմիջապես զանգահարեք շտապ օգնություն (103 / 112)…». The booking (with the full assessment), its alert and the audit entries `booking.created` and `alert.created` are committed in **one transaction** (§9.2).

**13. Alert (`orchestration/notifications.py`)**: `Alert(CRITICAL, "P1 IMMEDIATE · ACS_PATHWAY")` with `details` (coded findings in English, age, the patient's name, phone and original words). It is stored as `QUEUED` in that same transaction; only after the commit does `schedule()` push it to every open dashboard and put it on the dispatch queue. The dispatcher picks the responder: CRITICAL alerts skip nurses (min rank 2) → **Dr. Grigoryan (D-01)**, who also speaks Armenian. Status `DISPATCHED`, acknowledgement deadline now + 60 s.

**14. Dashboard**: the doctor's browser receives the SSE event, the card appears with a red countdown ring, and a toast pops up. If nobody clicks **I'm handling this** within 60 s, the watchdog escalates the alert to the senior on-call (D-99).

---

## 6. Knowledge layer

The clinical knowledge is **data, not code**: three YAML files that a clinician can review without reading Python. They are loaded and **cross-validated at start-up**. If anything is inconsistent, the app refuses to start.

### 6.1 Ontology: `snomed_ct_subset.yaml` + `ontology.py`

Each concept has:
```yaml
- sctid: "29857009"
  key: chest_pain                       # internal name used by lexicon and rules
  fsn: "Chest pain (finding)"           # SNOMED Fully Specified Name
  body_system: cardiovascular
  terms: {en: "Chest pain", ru: "Боль в груди", hy: "Կրծքավանդակի ցավ"}
```
* **83 concepts** from SNOMED CT [1] across 18 body systems (neurological 16, respiratory 8, GI 8 …) plus **7 comorbidities** (diabetes, hypertension, heart disease, asthma, COPD, immunocompromised, pregnancy).
* **Validation:** every SCTID must be 6–18 digits with no leading zero, have a concept partition (`00`, or `10` for a long-format concept from a namespace, such as 154091000119106 |Decline in functional status|, which the International Edition contains), and have a valid **Verhoeff check digit** [19] (the checksum SNOMED uses). Keys and codes must be unique, and all 3 translations must exist.
* **Checked against the release.** A check digit only catches typos, not a *wrong* concept. `scripts/snomed_sync.py` asks a FHIR R4 terminology server (default https://tx.fhir.org/r4, which serves the International Edition) for every concept. `CodeSystem/$lookup` confirms that the concept is active and that its FSN equals the subset's. `ValueSet/$expand` with the ECL constraint `>> sctid` returns its ancestors. The first run (2026-07-01 edition) found 7 problems: Otalgia 16001004 is inactive (→ Pain of ear 301354004); 50582007 is *Hemiplegia* (→ Hemiparesis 20022000); 280816001 is *Facial palsy* (→ Weakness of face muscles 95666008); and four FSNs had different wording. `make snomed-check` repeats the comparison and exits non-zero on any drift.
* **IS-A hierarchy** (`snomed_ct_hierarchy.yaml`, generated): each concept's direct parents and transitive ancestors up to 138875005 |SNOMED CT Concept|, 285 ancestor concepts in all, with their preferred terms. At start-up the app checks that every concept has an entry, sits under 404684003 |Clinical finding| and has the release's FSN. `ontology.is_a()`, `ancestors()`, `parents()` and `expand("<< sctid |term|")` use it. The API returns `is_a` and `ancestors` per concept, and the Knowledge page shows the parents.

### 6.2 Lexicon: `lexicon.yaml` + `lexicon.py`

How each concept is **said**. Armenian and Russian are heavily inflected and have free word order, so plain word lists don't work. The lexicon combines:

**Stems** (30), shared building blocks per language:
```yaml
PAIN:  {en: '(?:pain\w*|hurt\w*|ache\w*|…)', ru: '(?:бол(?!езн|ьниц…)\w*|ноет|ломит)', hy: '(?:ցավ\w*)'}
CHEST: {en: '(?:chest)', ru: '(?:груд(?!нич…)\w*|за\s+грудиной)', hy: '(?:կրծք\w*|կուրծք\w*)'}
```
Negative look-aheads avoid traps: `голов(?!окруж)` stops "головокружение" (dizziness) from counting as "head", and `հազ(?!ար|իվ)` stops «հազար» (thousand) and «հազիվ» (barely) from counting as "cough".

**Two matcher types** (`lexicon.py` compiles each to a regex wrapped in Unicode word boundaries):

| Type | Example | Matches |
|---|---|---|
| **Phrase** (1,145) | `'heart attack'`, `'не дыш\w*'` | that exact pattern |
| **Proximity** (77) | `{near: [CHEST, PAIN], window: 4}` | both stems in the **same clause**, in **any order**, at most 4 tokens apart: "chest pain", "pain in my chest", "болит грудь", "грудь болит", «կուրծքս ցավում է» |

**Exemplars**: short canonical phrases per concept for the fuzzy fallback (§7.6).

**Modifiers**: cue patterns for `severe`, `mild`, `sudden`, `worsening`, `chronic`, `radiating`, `ongoing`, and two mechanism-of-injury modifiers added in lexicon 2.1, `penetrating` (stab and gunshot wounds) and `high_energy` (falls from a height, struck by a vehicle); optional *targets* (radiating only on chest/abdominal/back/flank pain; ongoing only on seizure and nosebleed; penetrating only on injury; high-energy on injury and head injury); some are *sentence-scoped*. Lexicon 2.3 adds two *document-scoped* risk modifiers, `vte_risk` and `malaria_risk` (§6.3). Lexicon 2.6 adds `worst_ever` ("the worst headache of my life", "never had one like this"; sentence-scoped, headache only), `uncontrolled` ("won't stop bleeding", «не останавливается», «չի դադարում»; sentence-scoped, bleeding and vaginal bleeding) and the document-scoped `allergen_exposure` (a sting, peanuts, an injection, "an allergic reaction"; on wheezing, breathlessness, fainting, unconsciousness and cyanosis).

**Negation**: `pre` cues (no, нет, без, առանց, չի…), `post` cues (нет, չունեմ, absent…), `pseudo` cues that cancel negation ("doesn't **go** away", «չի **անցնում**», "не **могу**"), and `terminators` that end a negation scope (but, но, բայց, and, и, և…).

**Temporality**: `historical` cues (last year, 2 years ago, в прошлом году, անցյալ տարի…), `current` cues (since, still, now, с утра, հիմա…), `scope_breakers`, (lexicon 2.1) `event_anchors` with `event_recent`: a recent time phrase next to a birth or an operation dates that event, and (lexicon 2.6) `recurrence` cues ("now it is back", «опять болит», «նորից սկսվեց») that make earlier past findings current again (§7.7).

**Demographics**: patterns for age in years, months and weeks, infant and elderly cues, pregnancy, and postpartum.

**Vitals**: temperature context words. **Semantic stopwords**: words the semantic fallback must ignore ("ever", "это", «արդեն»).

### 6.3 Rules: `inference_rules.yaml` + `rules.py`

**Levels:**

| Level | Code | Min score | Max wait (demo setting) | Colour |
|---|---|---:|---:|---|
| P1 | IMMEDIATE | 85 | 0 min | red |
| P2 | EMERGENT | 65 | 10 min | orange |
| P3 | URGENT | 40 | 60 min | yellow |
| P4 | STANDARD | 25 | 4 h | green |
| P5 | NON_URGENT | 0 | 24 h | blue |

> **Designed for Shtap:** the 0–100 score, the P1–P5 thresholds, the acuity weights, the modifier points, the routing table and the acknowledgement deadlines are this project's own design choices, informed by but **not taken from** MTS/ESI. They have not been clinically validated.

**Acuity weights**: one number per concept, for example respiratory arrest 100, unconscious 95, chest pain 60, fever 32, cough 16, runny nose 6.

**Modifier adjustments**: penetrating +20, severe +14, high-energy +12, ongoing +10, sudden +6, worsening +6, radiating +6, mild −8, chronic −10.

**Scoring constants**: burden factor 0.15, burden cap 15, context cap 10, semantic weight factor 0.85, lexicon confidence 0.95.

**102 rules** (57 syndrome, 23 demographic, 20 red flag, 2 vital). Each has conditions, effects and a written **clinical rationale**:
```yaml
- id: NEURO_STROKE_MULTI
  title: "Suspected stroke (≥2 FAST signs)"
  category: syndrome
  when: {any: [hemiparesis, facial_droop, slurred_speech], min_any: 2}
  then: {floor: 1, add: 15, flags: [STROKE_PATHWAY]}
  rationale: "Two or more FAST signs carry high positive predictive value for stroke…"
```

**Condition vocabulary**: `all`, `any` + `min_any`, `none`, `any_groups`, `modifiers_all`, `modified_any`, `age_min`, `age_max`, `sex`, `pregnant`, `postpartum`, `comorbidities_any`, `temperature_min`, `any_finding`.

**SNOMED CT subsumption in rules**: in `any`, `none`, `any_groups` and `modified_any`, an item may be an Expression Constraint Language constraint: `<< sctid |term|` (the concept and all its descendants) or `< sctid` (descendants only). It is expanded through the IS-A hierarchy when the rules load, and the term must match the release. The shock rule uses it:
```yaml
- id: BLEED_SHOCK_SIGNS
  when:
    any_groups:
      - ["<< 131148009 |Bleeding|", melena]                       # every bleeding finding in the subset
      - ["<< 3006004 |Disturbance of consciousness|", confusion]  # fainting, unconscious, drowsy
  then: {floor: 1, add: 15, flags: [HAEMORRHAGE_PATHWAY]}
```
`<< 131148009 |Bleeding|` expands to bleeding, vaginal bleeding, haematemesis, haematochezia, nosebleed **and haemoptysis**: the release files coughing up blood under *Bleeding*, which the earlier hand-written list missed. Until rules r6 the same rule (then `GI_BLEED_SHOCK_SIGNS`) also took dizziness as a shock sign, so "a nosebleed and a bit dizzy" got an ambulance. Since r7 (REPORT §6.14) any bleeding with dizziness is `BLEED_WITH_DIZZINESS` (P2, also written with `<< 131148009 |Bleeding|`), while heavy bleeding (`BLEED_HEAVY_SHOCK_SIGNS`), bleeding that will not stop (`BLEED_UNCONTROLLED_SHOCK_SIGNS`) and gastrointestinal bleeding (`GI_BLEED_SHOCK_SIGNS`: haematemesis, melaena or haematochezia) with dizziness stay P1.
**Effects**: `add` (points), `floor` (minimum urgency), `flags` (pathway tags such as `STROKE_PATHWAY`).

**Risk context** (rules r5, lexicon 2.3). Two modifiers attach to their target findings from **anywhere in the message**, because people state them in a separate sentence ("My leg is swollen. I left hospital last week."): `vte_risk` (a recent hospital stay, operation, bed rest or long flight → leg swelling and leg pain) and `malaria_risk` (any mention of malaria → fever and chills). A negation right next to the cue cancels it ("no malaria", «нет малярии»); a negation further away is ignored, because wrongly keeping the risk only raises urgency. Eight rules added after the external benchmark use them and three new concepts (leg pain, erythema, trismus): `VASC_SUSPECTED_DVT` (swollen leg with pain or redness → P3), `VASC_DVT_WITH_RISK` (→ P2, NICE NG158), `SKIN_CELLULITIS_FEVER` (→ P3), `INF_MALARIA_RISK` (→ P2), `RESP_LRTI_OLDER_ADULT` (cough + fever at 65+ → P3, CRB-65), `MSK_BACK_PAIN_NEURO` (back pain + numbness → P3), `PED_BLOODY_DIARRHOEA` (→ P2) and `RF_TRISMUS` (→ P2).

**Third review** (rules r7, lexicon 2.6, subset 2.4; REPORT §6.14). Eleven rules and two verified concepts, 400991008 |Non-blanching rash (disorder)| and 276853009 |Self inflicted injury (disorder)|:
* a rash that does not fade under a glass: with fever `INF_NON_BLANCHING_RASH_FEVER` (P1), alone `SKIN_NON_BLANCHING_RASH` (P2), NICE NG240 [24];
* "the worst headache ever" / "never had one like this": `NEURO_WORST_HEADACHE` (P2, possible subarachnoid haemorrhage), NICE CG150 [25];
* wheezing, breathlessness, fainting, unconsciousness or cyanosis after an allergen (`allergen_exposure`): `RF_ANAPHYLAXIS_EXPOSURE` (P1, WAO 2020 criterion 2 [14]). `RF_ANGIOEDEMA_WITH_RESP` (criterion 1) no longer counts a rash as the second criterion;
* self-inflicted injury: `MH_SELF_HARM` (P2), with bleeding that will not stop `MH_SELF_HARM_BLEEDING` (P1), NICE NG225 [26];
* bleeding that will not stop (`uncontrolled`): `BLEED_UNCONTROLLED` (P2); with dizziness P1; and the bleeding split above.

The lexicon also reads a stiff neck with an intensifier ("my neck is very stiff"), "my throat feels tight", Armenian blue lips and "my baby is blue", "I'm suffocating" (severe breathlessness) and "seizing". A first-person "I lost consciousness" is read as a faint, because the patient has come round; "he lost consciousness" stays *unconscious* (safety bias). `tests/test_rule_coverage.py` gives every rule one input that must fire it.

**Fourth review** (rules r8, lexicon 2.7, subset 2.5; REPORT §6.15). Emergencies written the way a clinician types them. One verified concept, 267064002 |Retention of urine (disorder)|, four modifiers and six rules:
* chest, back or abdominal pain described as tearing or ripping (`tearing`): `VASC_TEARING_PAIN` (P2), the high-risk pain feature of the aortic dissection detection risk score [27];
* green (bile-stained) vomit (`bilious`): `PED_BILIOUS_VOMITING` (P2 under 5 years, NICE CG84 [10]) and `GI_BILIOUS_VOMITING` (P3 at any age);
* a sore throat with drooling, saliva that cannot be swallowed, a muffled voice or stridor (`airway_compromise`, sentence-scoped): `ENT_AIRWAY_COMPROMISE` (P2) [29];
* a limb that looks bent or out of place after an injury (`deformity`): `TRAUMA_DEFORMITY` (P3, MTS limb problems);
* "I can't pee": `GU_URINARY_RETENTION` (P3) [28].

The lexicon now reads "isn't responding", "isn't waking up", "hasn't come round", "he had a fit" (not "a fit of coughing"), pain between the shoulder blades, "I fell", "a cut on my finger", «порез», «կտրվածք», and a rash that does not fade *when pressed* in Russian and Armenian wording («не проходит при нажатии», «սեղմելիս չի անցնում»). "Responding to" means unresponsiveness only with a person or a stimulus after it ("not responding to paracetamol" is a fever that persists). Bleeding that has stopped is not current bleeding; "hasn't stopped" still is. `tests/data/clinical_probe_cases.yaml` (102 cases) keeps these from regressing.

**Real patients' posts** (rules r9, lexicon 2.8, subset 2.6; REPORT §6.16). Three verified concepts, 300848003 |Mass of body structure (finding)|, 14302001 |Amenorrhea (finding)| and 80182007 |Irregular periods (finding)|, weighted as standard bookings (P4). The lexicon reads "lungs hurt" as chest pain, "a weird drop in my heart rhythm" as palpitations, "diahrea", a dog's tooth scraping the skin and a sore shoulder or wrist. It no longer reads puzzlement as confusion ("this has me very confused"), one side of the lip or face as one side of the body, or a simile ("feels like I'm being stabbed", "electric shocks in my neck") as an injury. The typo layer leaves real English words alone (`app/knowledge/data/spelling_protected_en.txt`, generated by `scripts/spelling_protected.py` from a public-domain dictionary: "tried" is not "tired"), and pronouns and look-alikes ("anything", "rough") are fuzzy-layer stopwords.

The sources are paraphrased from the Manchester Triage System [5], ESI v4 [6], NICE NG51 (sepsis) [7], NG143 (fever in under-5s) [8], CG176 (head injury) [9], CG84 (gastroenteritis and dehydration in under-5s) [10], the ESC acute coronary syndrome guideline [11], FAST/BE-FAST [12, 13], WAO anaphylaxis criteria [14], BTS/SIGN asthma [15], ILAE (status epilepticus) [16], the Glasgow-Blatchford score (upper-GI bleeding) [17], WHO (postpartum haemorrhage) [18], and NICE NG240 (meningococcal disease) [24], CG150 (headache) [25] and NG225 (self-harm) [26]. Numbers in square brackets refer to [§19](#19-references).

### 6.4 Start-up cross-validation (`knowledge/__init__.py`)

The app refuses to start if:
- any SCTID is invalid, or any key or code is duplicated, or any translation is missing;
- a concept is missing from the SNOMED CT hierarchy, is not under |Clinical finding|, or its FSN differs from the release;
- a rule's SNOMED CT constraint is malformed, names a concept outside the subset and its ancestors, has the wrong term, or matches nothing;
- a lexicon entry names an unknown concept, or a concept has no lexicon entry;
- a rule references an unknown concept, modifier or comorbidity, or has an unknown condition key, or has no effect;
- a concept has no acuity weight;
- the level thresholds don't decrease from P1 to P5.

All of these are tested in `tests/test_knowledge_base.py`.

---

## 7. NLP pipeline

`SymptomExtractor.extract(text)` in `nlp/extractor.py` runs these steps in order:

```mermaid
flowchart LR
  A[normalised text] --> T[0 typo fixes]
  T --> B[1 lexicon mentions]
  B --> C[2 suppress contained]
  C --> D[3 negation]
  D --> E[4 semantic fallback]
  E --> F[5 temperature]
  F --> G[6 fever reconciliation]
  G --> H[7 temporality]
  H --> I[8 aggregate to findings]
  I --> J[9 modifiers]
  J --> K[10 demographics]
```

### 7.1 Normaliser (`normalizer.py`)
NFC composition → strip Russian stress marks → lower-case → remove Armenian in-word marks (`՛ ՜ ՞ ՟`: «ցավո՞ւմ» → «ցավում») → map `։`→`.` and `՝`→`,` → unify apostrophes, quotes, dashes and non-breaking spaces → `ё`→`е` → an ASCII `:` after an Armenian letter becomes `.` → collapse whitespace. All character offsets refer to this normalised string.

### 7.2 Language identification (`language.py`)
The three languages use **three different alphabets**, so counting letters per script is fast and close to perfect, with no model needed. `primary` = the script with the largest share. `mixed` = True if the second script has ≥ 20% of the letters (code-switching is very common in Armenia). **All matchers run on all text regardless of language**, so mixed sentences like «Գլուխս ցավում է, и температура 39,6» are fully understood. For native-script text the detected language only decides the language of the reply.

The exception is Latin script, because many people type Armenian and Russian in Latin letters ("glukhs cavum e", "bolit golova"). See 7.2a.

### 7.2a Armenian and Russian in Latin letters (`romanized.py`)
Off-the-shelf language-ID tools only know Armenian and Russian in their own alphabets, and hand-written word lists break on any sentence they don't cover. So Shtap lets its **own knowledge base** decide. Latin text that is not mixed with another alphabet is read **three ways**:

1. **as English**, unchanged;
2. **as Armenian**: transliterated to Armenian letters (`glukhs cavum e` → `գլուխս ցավում է`);
3. **as Russian**: transliterated to Cyrillic (`golova bolit` → `голова болит`).

Then three steps pick a reading:

1. **Spelling gate.** A romanized reading is eligible only if its spelling is more typical of its language than the original is of English. "Typical" is the mean log-probability per letter pair under a small model **learned from the lexicon's own text** (patterns, exemplars, cue words; add-one smoothing). This keeps "Can I reschedule…" in English even though *can* is ցան, a rash, in Armenian. Ordinary English stops here, so English requests cost about the same as before.
2. **Findings.** Among English and the eligible readings, the one in which the lexicon recognises the most findings wins (a lexicon-only extraction, so it stays cheap even with the HuggingFace backend).
3. **Tie → spelling.** For non-clinical text (0 findings everywhere), or a loanword such as *insult* (stroke) that both Armenian and Russian use, the most typical spelling wins. Text with fewer than 8 letters ("ok", "barev") stays English: too little to go on.

Romanization is not standardised. *c* or *ts* can mean ց or ծ, *x* can mean խ or ղ, *t* can mean տ or թ, and Russian soft signs are usually left out. Transliteration therefore picks one letter, and the romanized reading uses a **widened copy of the lexicon**: every Armenian or Cyrillic letter in every pattern (symptoms, modifiers, temporality, demographics, negation) also accepts its usual confusions, and ը / ь / ъ become optional. Whole words the lexicon knows are snapped to their native spelling ("che" → չէ, "der" → դեռ, "jermutyun" → ջերմություն), so token-based cues such as negation still work. Colloquial "a" (ա) for "is" is read as է.

The response says `language.romanized: true`, and `normalized_text` holds the transliterated text. Staff alerts show "HY (Latin letters)" and the text as the system read it, so a misreading is easy to spot. The development set `tests/data/romanized_cases.yaml` (31 vignettes × 2 languages = 62 inputs, written by the authors while building `romanized.py`) must give the same language, findings and priority as the native-script originals; all 62/62 do (evaluation report §7). That measures fit, not generalisation: there is no held-out romanized corpus yet.

### 7.3 Tokenizer (`tokenizer.py`)
The regex `\d+(?:[.,]\d+)?|\w+(?:['-]\w+)*|[.,;:!?()]` produces tokens with start/end offsets and indexes. Punctuation tokens split **clauses**, and `. ! ? ;` split **sentences**. Binary search maps character offsets to token indexes.

### 7.3a Typo layer (`spelling.py`, lexicon 2.6)
The third review swapped two letters in the longest word of each held-out input and urgency dropped on 22 of 75 ("bledeing very heavily": P1 → P5). Step 0 of the extractor (`SymptomExtractor._typo_fixes`) corrects such words before anything else runs:

* **Vocabulary:** the stems are the literal letter runs (4+ letters) of every pattern the extractor reads: concept matchers, modifiers, ages and pregnancy, time cues, temperature words. So the vocabulary is exactly the lexicon's, in three languages.
* **One edit only**, towards a stem: a swap of two neighbouring letters (stems of 4+ letters, also across the end of the stem: «сильенйшая» → «сильнейшая»), or one missing or extra letter (stems of 6+). A wrong letter is **not** corrected, because it too often gives another real word ("fewer" → "fever"); neither is a missing last letter of the stem ("painting" is not "pains" + "ting").
* **Safeguards:** only words of 5+ letters; the first letter must match; a word that already starts with the stem is left alone (the pattern rejected it on purpose, e.g. «кровать», a bed); negation words and stopwords are never touched; two different corrections that tie cancel each other.
* **Kept only if it reads:** a correction survives only if some pattern reads the corrected word that did not read it before, and every pattern that read it before still does.

The whole pipeline then runs on the corrected text, and every span is mapped back to what the patient typed: the highlight is marked *approximate* and the evidence's matcher starts with `spelling(typed→corrected)`. The layer changes no clean development sentence (tested). `TRIAGE_SPELLING=false` turns it off, for ablations only. Results: `docs/evaluation.md` §8 (one typo per input: held-out 73/75 keep their level with the layer, 52/75 without; development 212/213 vs 164/213).

### 7.4 Extraction steps in detail
0. **Typo fixes** (§7.3a): the steps below read the corrected text.
1. **Lexicon mentions.** Each phrase matcher runs `finditer`. Each proximity matcher pairs every A-stem with the **nearest** B-stem that doesn't overlap it, is within the window, and has no punctuation between. The words between them are recorded as the **gap** (used by negation).
2. **Suppress contained mentions.** A mention fully inside a *longer phrase* of a *different* concept is dropped: «нос не дышит» (blocked nose) must not also yield "не дышит" (not breathing), and "vaginal bleeding" must not also yield generic bleeding.
3. **Negation** (§7.5) is checked for every mention.
4. **Semantic fallback** (§7.6) runs only on tokens no lexicon matcher **or modifier cue** covered.
5. **Temperature.** Numbers 2–3 digits long with an optional unit (°, °C, °F, градус, աստիճան). Fahrenheit is assumed for an `f` unit, or for 93–110 without a unit, and converted to °C. Only values from 34 to 43.5 °C count. Without a unit, a temperature word must be within 3 tokens. The highest value wins.
6. **Fever reconciliation.** A measured ≥ 38 °C **overrides** a textual "no fever" (or adds *fever* if it wasn't mentioned). A measurement < 37.5 °C **negates** a fever mention («температура 36,6»).
7. **Temporality** (§7.7) marks past-history mentions.
8. **Aggregation.** Mentions are grouped per concept into one `Finding`. It is *negated* if **all** its mentions are negated, and *historical* if all non-negated mentions are historical. The result is three lists: findings (present), negated, historical.
9. **Modifiers.** Each cue attaches to the **nearest** finding: within 5 tokens, same clause, no terminator in between. For sentence-scoped modifiers (radiating, sudden, ongoing, worsening) the window is 10 tokens within the same sentence. A cue overlapping a finding (distance 0) attaches to it. Document-scoped modifiers (`vte_risk`, `malaria_risk`) attach to every target finding in the message unless a negation sits right next to the cue.
10. **Demographics.** Age from weeks, months or years patterns (weeks ÷ 52, months ÷ 12); otherwise infant ≈ 0.5 y, elderly ≈ 75 y. Pregnancy uses the negation checker («հղի չեմ» = not pregnant). Postpartum ("gave birth", «после родов», «ծննդաբերել»). Durations like "болит 2 года" are deliberately **not** read as age.

### 7.5 Negation (`negation.py`)
An adaptation of NegEx [2] (trigger cues with a limited scope, pseudo-triggers and scope terminators), extended to Armenian and Russian; ConText [3] generalises the same idea to temporal status (§7.7). For a finding covering tokens `first..last`:

| Scope | Where | Example |
|---|---|---|
| **gap** | between the two stems of a proximity match | "голова **не** болит", «գլուխս **չի** ցավում» |
| **pre** | up to 4 tokens before | "**no** fever", "**нет** температуры", «**առանց** ջերմության» |
| **post** | up to 3 tokens after, not counting fillers ("has now", «у него», «արդեն») | «ջերմություն **չունեմ**», "температуры у него **нет**", "the fever has now **gone away**" |
| **list** (lexicon 2.3) | a cue that ends the clause, back across "or" / «или» / «կամ»; or a negation that opens a comma list ending in "or" | «Փորացավ **կամ** ջերմություն **չունի**», "does **not** have fever, chills, nausea **or** vomiting" |

* Scopes **stop** at punctuation and terminators (but, но, բայց, **and**, и, և…).
* **Pseudo-negation:** a cue followed by a pseudo word is ignored, because it expresses persistence or inability, not absence: "doesn't **go away**", «**չի անցնում**», "**не могу** дышать".
* **Safety bias:** because "and" ends the scope, "no fever **and** chest pain" reports chest pain as **present**. When a sentence is ambiguous, the system chooses over-triage.
* **Russian «и» in a negated list** (lexicon 2.3) counts only when the earlier noun is not nominative: «Боли в животе и температуры нет» (genitive) negates both, «боль в груди и температуры нет» keeps the chest pain. A list cue must end the clause.
* **A cue inside another finding's phrase** (lexicon 2.5) negates nothing else: in «**не** чувствую ног после падения» the «не» belongs to «не чувствую ног» (numbness), so the fall stays present.
* **Relative clauses** are skipped: «Температура, **которая была вначале,** уже прошла» negates the fever. **Armenian «առանց»** ("without") negates only the next word, so «առանց արյան լուծ» ("diarrhoea without blood") keeps the diarrhoea.

### 7.6 Semantic fallback (`semantic.py`)
This catches typos and paraphrases that the lexicon and the typo layer (§7.3a) missed ("shortnes of breth").

* **Candidates:** windows of 1–4 consecutive tokens over **uncovered** tokens in each clause. A window must contain a real word (≥ 4 letters) that isn't a stopword.
* **Default backend: character-trigram TF-IDF.** Words are padded (`#word#`), cut into 3-letter grams and weighted by IDF over all exemplars. Similarity is the cosine × √(length ratio), so a short fragment can't match a long exemplar. A **bidirectional token-alignment guard** then requires every content word on each side to have a fuzzy match ≥ 0.4 on the other side ("хочу продлить" ≠ "хочу умереть"). Threshold **0.64** (tuned, see below).
* **HuggingFace backend** (`TRIAGE_SEMANTIC_BACKEND=transformer`): `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (118 M parameters, multilingual, trained by knowledge distillation [4]), run from its official **int8 ONNX export** (`onnx/model_quint8_avx2.onnx`, 118 MB, revision pinned) with ONNX Runtime and the `tokenizers` library. No PyTorch is needed and start-up is under a second. Sentence embedding = mean of the token embeddings over the attention mask, L2-normalised, as sentence-transformers computes it. Exemplars and windows are embedded and compared by cosine. Threshold **0.97** (tuned). The model comes from the Hugging Face Hub cache, or offline from `TRIAGE_TRANSFORMER_DIR`, which the Docker image sets when built with `--build-arg SEMANTIC_BACKEND=transformer`. If the libraries or the model are missing, it falls back to char n-grams with a warning, and `versions.semantic_backend` in every response names the backend that actually ran.
* **Threshold tuning** (`scripts/tune.py` → `docs/tuning.md`, `make tune`). For each backend it sweeps the threshold over development data only: the level corpus (cross-lingual + development probes + adversarial, 369 inputs), the 6 no-findings messages, and `tests/data/semantic_probes.yaml`. That file holds 34 misspellings, classical-orthography Armenian and paraphrases the lexicon misses (a test checks this), and 23 look-alikes that must stay unmatched. Objective: (1) most inputs at the reference level, (2) most net correct fuzzy matches (recovered − false findings), (3) the midpoint of the longest tied run. Results (re-tuned after the RepVig fixes, REPORT §6.16): char trigrams **0.64** (run 0.62–0.66; it was 0.62, and the older 0.60 let «հազիվ» "barely" become cough) and MiniLM **0.97** (a one-point run; it was briefly 0.96 after the fourth review, until pronouns such as "anything" became fuzzy-layer stopwords). `tests/test_tuning.py` and `tests/test_transformer.py` fail if a default leaves its run. At the tuned thresholds char trigrams recover 20/34 probes and MiniLM 7/34, none that the trigrams miss; 6 of those 7 are corrected by the typo layer before either fallback runs. That is why char trigrams stay the default.
* **Guards (both backends):**
  * **Polarity:** the window and the exemplar must agree on negation. Without this, «եմ շնչում» (I *am* breathing) matched «չի շնչում» (*not* breathing).
  * **Stopwords:** "ever" must never become "fever".
  * **Modifier tokens excluded:** «սաստիկ» (severe) must not become "chills".
  * **The lexicon's decision stands** (lexicon 2.7): if the lexicon reads a window's words on their own as the same concept, it saw them in the message and turned them down there through their context ("the bleeding *stopped*", "unresponsive *to paracetamol*"), so the fuzzy match is dropped (`SymptomExtractor._lexicon_reads`).
* Matches are taken greedily by score with no overlaps. Confidence = similarity (max 0.99). The finding weight is × 0.85, and an urgent result driven by a fuzzy match triggers **human review**.

### 7.7 Temporality (`extractor._mark_historical`)
A simplified form of the temporality part of ConText [3]: cue words decide whether a finding is current or past history. The text is split into segments at punctuation and at scope breakers (and, but, и, но, և, բայց…). A segment containing a **historical** cue and **no current** cue marks its mentions as historical:

| Text | Result |
|---|---|
| "I had chest pain **last year**" | chest pain → past history |
| "Chest pain **since** last year" | present ("since" is a current cue: safety first) |
| "Had a stroke years ago, **now** severe headache" | stroke → past; headache → present |
| "Last week I had chest pain, **now it is back**" | present (lexicon 2.6: a `recurrence` cue in a later clause makes the patient's earlier past findings current again; a relative's illness stays history) |
| "Severe bleeding after giving birth **2 weeks ago**" | present: the time phrase dates the birth (event anchor) |
| "Chest pain after my operation **3 years ago**" | past history: only recent (weeks) phrases are re-read |
| "A woman with a **history of** asthma **has** shortness of breath" | asthma context only; breathlessness → present (lexicon 2.3: the main verb ends a "history of" phrase) |
| "My father **died of** a heart attack, I want a cholesterol test" | heart attack → history (lexicon 2.5: a relative's past illness) |
| "My mother had a stroke **an hour ago**" | present: "an hour ago" is a current cue |
| "My husband had a seizure" | present: a relative's symptom is never made history |

**Family history** (lexicon 2.5), the *experiencer* property of ConText [3]. `family_history` cues ("family history", "runs in the family", «наследственн…», «ժառանգական») make every finding in the segment history. `relative_history` cues, a parent, grandparent, sibling, aunt or uncle with a past-tense verb ("my father died", «у отца был», «մայրս … տարել է»), do so only for `relative_targets`: the diagnoses people name, heart attack and stroke. A spouse or child is not in the list, because people book appointments for them, and a symptom is never a target. Current cues still win, and lexicon 2.5 adds minutes, hours and days ago, "just now" and "last night" to them.

**Event anchors** (lexicon 2.1): a recent time phrase (weeks) within three words after, or two words before, a birth or an operation (gave birth, после родов, ծննդաբերելուց, surgery, операции, վիրահատ…) says when that event happened, so it does not make the symptom historical. Armenian puts the time first («երկու շաբաթ առաջ ծննդաբերելուց հետո»), hence both directions. Phrases in months or years keep their past-history reading. Safety bias: when in doubt, the symptom stays current.

Measured vitals are never historical.

---

## 8. Inference engine

`InferenceEngine.evaluate(findings, context)` in `engine/inference.py`:

```
finding_score(f) = weight(f) [× 0.85 if semantic] + Σ modifier adjustments      (clamped 0..100)
base             = max finding_score                         (the "dominant" finding)
burden           = min(15, 0.15 × Σ other finding scores)
rule adds        = Σ add of fired rules; demographic + vital rules share a cap of 10
score            = clamp(base + burden + rule adds, 0, 100)
level            = first level whose min_score ≤ score
level            = min(level, every fired rule's floor)       ← safety floors
if a floor raised the level: score = max(score, that level's min_score)
```

**Why each piece exists:**
* **Dominant + capped burden:** many mild symptoms shouldn't add up to an emergency (8 cold symptoms ≠ P1), but they do add a little.
* **Context cap (10):** age bands, comorbidities and temperature are *risk multipliers*. On their own they can't push a mild case into P1. High-risk demographic patterns use **floors** instead.
* **Floors only raise urgency.** A high-risk pattern (FAST-positive stroke, fever in an infant under 3 months, postpartum haemorrhage) can **never be averaged away** by other mild findings.
* **Explainability:** every point is a `ScoreComponent` in the response (`score_breakdown`). Every fired rule comes with its title and rationale (`fired_rules`).

**`_matches(condition, findings, context)`** checks every present key in a condition. All must hold (AND). Missing context, such as unknown age, makes age conditions **false**.

**After inference** (`engine/triage_service.py`):
* **Demographics merge:** values from the request win over values inferred from text, and `sources` records where each value came from.
* **Patient details in the result:** every fired rule lists the patient details it needed (`fired_rules[].patient_factors`: age, sex, pregnant, postpartum, temperature or a comorbidity), so the result card can show the details the patient gave and which of them changed the outcome.
* **Confidence** = the average finding confidence weighted by finding score (0.3 when nothing was found).
* **Human review** if any of these apply: `no_recognised_symptoms`, `language_not_identified`, `low_extraction_confidence` (< 0.75), or `high_acuity_driven_by_fuzzy_match` (the dominant finding is semantic and the level is ≤ P3), or `conflicting_patient_details`: once the form and the text are combined, the details cannot all be true (male and pregnant, male and a recent birth, pregnant and a birth in the last 6 weeks, or a pregnancy or birth below age 10 or above 60; `Demographics.conflicts`). Nothing is dropped to resolve a conflict: a pregnancy or birth can only raise urgency, so the urgent reading is kept and the request is held for a nurse. The form also hides the pregnancy options for a male patient and makes *Pregnant* and *Gave birth < 6 weeks ago* exclude each other.
* **Recommendation:** localised advice per level (`engine/messages.py`) in the response language (the UI's choice, or else the detected language), with a neutral review note if needed ("this result should be confirmed by a nurse"; a check alone sends nothing to staff, so it never promises that a nurse will review anything).
* **Nothing recognised** (`no_recognised_symptoms`, e.g. gibberish or "I need an appointment"): the score sits at its floor, so instead of P5 advice ("self-care is appropriate") the recommendation says urgency could not be assessed, asks for a sentence about what the patient feels and gives the emergency number. The UI shows "We couldn't recognise any symptoms" with no priority badge and an *Edit description* button.
* **Highlights:** `source_text` is the text as received (Unicode NFC) and `highlights` lists, for every finding, the words of that text it was read from (`present` / `negated` / `historical`, plus `approximate` for fuzzy matches), without overlaps. Offsets survive normalisation (`normalize_with_offsets` records where every character came from), transliteration (each Latin word maps to the native word it became) and typo correction (§7.3a), so romanized input is highlighted in the Latin letters the patient typed, and a corrected word in the spelling the patient used (marked `approximate`).
* **Privacy:** the log line contains the assessment ID, language, level, score, SNOMED codes and rule IDs, **never the text**.

---

## 9. Orchestration

### 9.1 Priority router (`router.py`)

| Level | Action | Booking | Alert |
|---|---|---|---|
| P1 | `EMERGENCY_INTERCEPT` | **stopped**; patient told to call 103 / 112 | CRITICAL |
| P2 | `CLINICIAN_CALLBACK` | **paused**; call-back within 10 min | HIGH |
| P3 | `FAST_TRACK` | same-day slot (+30 min, physician) | NORMAL (heads-up) |
| P4 | `STANDARD_BOOKING` | standard slot (+3 h) | none |
| P5 | `ROUTINE_BOOKING` | routine/telemedicine (+1 day) | none |
| Needs review and P3–P5 | `NURSE_REVIEW` | **held** | NORMAL |

Pathway flags `MENTAL_HEALTH_CRISIS`, `STROKE_PATHWAY` and `SEPSIS_SCREEN` always raise the alert to at least HIGH. Uncertain cases are **never silently auto-booked**.

### 9.2 Booking service (`booking.py`)
`request(BookingInput)`:
1. Runs triage in a worker thread.
2. Asks the router for a decision.
3. Builds the `Booking` with its status and, if not intercepted, an appointment. A preferred time is honoured only if it's in the future and the case isn't fast-tracked.
4. Composes the localised message.
5. Builds the `Alert`:
   - title: `P1 IMMEDIATE · STROKE_PATHWAY`;
   - summary text;
   - **details**: coded findings in English, age, pregnancy/postpartum, any patient-detail `conflicts`, the patient's **name and phone** (from the appointment form), the **patient's original words**, language (plus `romanized` and `read_as`, the transliterated text, for Latin-letter input), score and rule IDs.
6. **Atomic write:** `AlertService.prepare(alert)` adds the alert's first history event (`queued`) and returns its `alert.created` audit entry; `BookingRepository.add(booking, alert, audit)` then commits the booking, the alert with its history and both audit entries in **one database transaction**. Only after that commit does `AlertService.schedule(alert)` push the alert to dashboards and put it on the dispatch queue. A crash *before* the commit leaves nothing behind (no booking that claims staff were alerted without an alert). A crash *after* it leaves a `QUEUED` alert that start-up recovery dispatches. Both cases are tested (`TestBookingAlertAtomicity`). Earlier versions wrote these in three separate transactions; the review of this guide found that gap.

### 9.3 Alert service (`notifications.py`)

**Lifecycle:**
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

* **Priority queue:** `asyncio.PriorityQueue` of `(priority, sequence, alert_id)`. CRITICAL (0) before HIGH (1) before NORMAL (2), first-in-first-out within a priority.
* **Dispatcher task:** takes the most urgent alert and calls `_dispatch`.
* **Choosing the responder** (`staff.select_responder`): consider on-duty staff at or above the minimum rank (**2 for CRITICAL**, so emergencies go to physicians first; if none is on duty, `_dispatch` falls back to any on-duty clinician). Use one rank per escalation step (nurses 1 → physicians 2 → senior 3, staying at the top). Within a rank, prefer someone who **speaks the patient's language**; ties go by staff ID.
* **Deadlines (demo defaults, configurable, not clinically validated):** CRITICAL 60 s, HIGH 300 s, NORMAL 1800 s.
* **Watchdog task** (every 5 s):
  * escalates every alert whose deadline has passed (step + 1, next rank, new deadline). At the top of the chain, where the next step would be the same person, it **re-pages them instead** (`reminded`, at most `MAX_REMINDERS` = 3 times) and then leaves the alert overdue at the top of the dashboard queue. Before this fix (found in v2 testing) an unanswered alert "escalated" to the senior on-call every timeout, forever: step 141 and 284 history entries after two hours;
  * **retries UNASSIGNED** alerts, so an alert raised while nobody was on duty is delivered as soon as someone starts a shift (a v1 bug).
* **Shift start:** `PATCH /staff/{id}` with `on_duty=true` also triggers an immediate retry.
* **Crash recovery:** on start-up, every `QUEUED` and `UNASSIGNED` alert is re-queued from the database. Because the booking and its alert are committed together (§9.2), every intercepted booking has a recoverable alert. Overdue `DISPATCHED` alerts are escalated by the watchdog. This was tested by restarting the Docker container.
* **Side effects after commit:** notification channels run only after the state change is saved: the log, an optional webhook with retries, and optional **Telegram** paging (`TelegramChannel`). A failing channel is recorded as `alert.channel_error` and never stops the others or the dashboard.
* **Telegram paging:** only CRITICAL and HIGH alerts (normal ones stay on the dashboard: alarm fatigue), only to clinicians who connected their Telegram (or are mapped by hand in `TRIAGE_TELEGRAM_CHAT_IDS`), on every dispatch, escalation and reminder.
* **Connect Telegram** (Telegram's *deep linking*): *Connect Telegram* on the dashboard asks `POST /telegram/link` for a one-time code and shows `https://t.me/<bot>?start=<code>` as a link and a QR code. Pressing *Start* in the bot sends `/start <code>`; `TelegramPoller` fetches it by long polling (outbound requests only, so it works behind nginx and on a laptop) and `TelegramLinks` redeems it. The code is random (192 bits), single use, expires after 10 minutes and is stored only as a SHA-256 hash, bound to the clinician who asked for it. Group chats and messages older than a code's lifetime are ignored. The dashboard shows the Telegram name it was linked to, so the clinician can check it is theirs; *Disconnect* (`DELETE /telegram/link`) or `/stop` in the chat removes it. Links and unlinks are audited; the clinician's own link takes precedence over the hand-made mapping. The message is the priority, the time left, a link and the alert reference: no name, phone, words or findings, because a chat is a third party and a phone can show it on a locked screen. Acknowledging stays on the signed-in dashboard, so identity comes from the account, not from a chat. The bot token is part of Telegram's URL, so errors are re-raised without it, the HTTP client's request logging is off, and a log filter masks anything shaped like a token (`core/logsafety.py`); all three are tested.
* **Acknowledgement** is idempotent: the second click changes nothing, and the identity comes from the token.
* **Closing the loop** (closed-loop communication: an alert is *sent, received, acknowledged and acted upon*):
  * `record_attempt()` logs an unanswered call (`contact_attempt` in the history). Calling is handling, so it acknowledges an open alert.
  * `resolve(outcome, note, safety_net)` sets `RESOLVED` and stores the outcome in `details.outcome` (code, who, when, note, whether safety-net advice was given). The codes follow the NHS Wales 111 final outcomes: `EMERGENCY_CARE`, `SEEN_TODAY`, `APPOINTMENT_BOOKED`, `ADVICE_GIVEN`, `NOT_REACHED`, `OTHER`. Resolving an alert nobody took yet acknowledges it too. Idempotent once resolved.
  * **Never closed silently:** `NOT_REACHED` needs `TRIAGE_MIN_CONTACT_ATTEMPTS` (default 3, as in NHS 111 and GP call-back practice) logged calls, and on a critical or high alert a note on what was done next; `OTHER` needs a note. A breach is `AlertStateError` (HTTP 409).
  * Escalation and dispatch treat a resolved alert like an acknowledged one: nobody is paged. The patient's tracker adds a final *dealt with* step, never the outcome itself.
* **Metrics** (`metrics(hours)`, `GET /alerts/metrics`): per priority, alerts raised, waiting, in progress, resolved, escalated and overdue; median and 90th percentile of time to acknowledge, to first contact (the first call, answered or not: the NHS 111 call-back clock) and to resolve, all measured from when the alert was raised; how many were acknowledged within their window; and the outcome mix.

**Optimistic read-modify-write** (`_mutate`): load the alert → apply the change → `save()` with a version check → on `ConcurrencyError`, reload and re-apply (up to 5 times). If the alert is already acknowledged, the change becomes a no-op. This guarantees an acknowledgement can never be overwritten by a dispatch that started earlier (tested deterministically).

### 9.4 Event bus (`events.py`)
Each SSE client subscribes and gets a bounded `asyncio.Queue` (100). Every alert or roster change is published to all queues. If a slow client's queue is full, its oldest event is dropped and a `resync` event is sent, so the client reloads its snapshot. Publishers are never blocked.

### 9.5 Accounts (`accounts.py`)
* `authenticate()` always runs a password hash, even for unknown users (a dummy hash), so response time doesn't reveal which usernames exist. Both successful and failed logins are audited.
* `seed_demo()` (dev only): creates the 5-person roster plus 6 accounts with the demo password.
* **A real team** (`scripts/manage_staff.py`, which calls `AccountService`): `create_clinician` adds a roster entry and its account together (role → step in the on-call chain: nurse 1, physician 2, senior physician 3; languages from hy/ru/en; off shift until they start one), `create_admin`, `set_password` and `set_active`. Deactivating blocks sign-in and ends the shift, so no alert is routed to someone who left, while the roster entry and history stay for the audit trail. Passwords need at least 10 characters and must not contain the username (length over complexity rules, NIST SP 800-63B). Every change is audited with the actor `cli`.

---

## 10. Persistence

### Tables (`persistence/db.py`)

```mermaid
erDiagram
  BOOKINGS ||--o| ALERTS : "may raise"
  ALERTS ||--|{ ALERT_EVENTS : history
  STAFF ||--o| USERS : account
  STAFF ||--o| TELEGRAM_LINKS : "Telegram chat"
  STAFF ||--o{ TELEGRAM_LINK_CODES : "one-time codes"
  BOOKINGS {
    string booking_id PK
    string status
    int triage_level
    json assessment
  }
  ALERTS {
    string alert_id PK
    int priority
    string status
    string assigned_to
    int escalation_step
    datetime ack_deadline
    json details
    int version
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
    string display
    datetime linked_at
  }
  TELEGRAM_LINK_CODES {
    string code_hash PK "SHA-256 of the code"
    string staff_id FK
    datetime expires_at
  }
  AUDIT_LOG {
    int id PK
    datetime at
    string actor
    string action
    string entity_id
    string detail
  }
```

* **`UTCDateTime`** column type: stores naive UTC and returns timezone-aware UTC. SQLite has no timezones, and without this, comparisons with `now()` would break.
* The **full assessment** is stored as JSON with each booking (clinical audit). It is serialised with Pydantic's `TypeAdapter`, which turns it back into the domain dataclasses.
* **SQLite settings:** `foreign_keys=ON`, `busy_timeout=5000`, `journal_mode=WAL` (readers don't block the writer).
* **PostgreSQL** via `asyncpg` in Docker. It's the same code; only the URL differs.
* Tests use a **temporary SQLite file**, not `:memory:`. An in-memory database must share one connection, and concurrent sessions on it can roll back each other's writes. This was found during testing; see ADR-0003.

### Repositories (`repositories.py`)
Each method is one short transaction that maps rows ↔ domain objects. The key one is `SqlAlertRepository.save()`:
```sql
UPDATE alerts SET …, version = version + 1
WHERE alert_id = :id AND version = :version_loaded
-- 0 rows updated → ConcurrencyError (someone else changed it first)
```
New history events are inserted in the same transaction. The audit log is append-only: the code has no update or delete path for it.

---

## 11. HTTP API

### Endpoints

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/api/v1/triage` | public, rate-limited | Classify one description |
| POST | `/api/v1/triage/batch` | staff | Classify up to 100 (QA) |
| POST | `/api/v1/bookings` | public, rate-limited | Book → triage → route → book / intercept / hold |
| POST | `/api/v1/bookings/track` | public, rate-limited | Patient status by reference (`{"reference": "BKG-…"}`): stages (received → appointment / sent to the clinic team → moved up → picked up) and the clinician's role. No name, phone, symptoms or staff names, so a leaked reference shows only how far a request got. POST keeps the reference out of URLs and logs |
| GET | `/api/v1/bookings`, `/bookings/{id}` | staff | List (summary, no text) / full booking |
| GET | `/api/v1/alerts?status=`, `/alerts/{id}` | staff | Alert feed (open first, most urgent first) / one alert |
| POST | `/api/v1/alerts/{id}/acknowledge` | rostered clinician | Acknowledge **as the signed-in user**; body `{note}` only |
| POST | `/api/v1/alerts/{id}/attempts` | rostered clinician | Log an unanswered call; body `{note}`; 409 once resolved |
| POST | `/api/v1/alerts/{id}/resolve` | rostered clinician | Record the outcome; body `{outcome, note, safety_net}`; 409 if closing too early, 422 for `OTHER` without a note |
| GET | `/api/v1/alerts/metrics?hours=24` | staff | Response times and outcomes per priority |
| GET | `/api/v1/alerts/policy` | staff | Acknowledgement time limits per priority, the reminder limit and the calls required before *could not reach* (the dashboard shows the server's real values) |
| GET | `/api/v1/events` | staff | Live stream (`text/event-stream`) |
| GET | `/api/v1/telegram` | staff | Whether Telegram paging is on and your Telegram is connected (the name it was linked to, never the chat ID) |
| POST, DELETE | `/api/v1/telegram/link` | rostered clinician | One-time connect link (10 min) / disconnect your Telegram (404 if not connected) |
| GET | `/api/v1/staff?on_duty=` | staff | Roster |
| PATCH | `/api/v1/staff/{id}` | staff (self) or admin | Duty status (`{"on_duty": true}` also retries unassigned alerts) |
| POST, GET | `/api/v1/auth/login`, `/auth/me` | public (rate-limited) / token | Sign in → JWT; who am I |
| GET | `/api/v1/ontology/concepts[/{sctid or key}]`, `/rules` | public | Knowledge base (transparency) |
| GET | `/api/v1/stats` | staff | Counters since start-up |
| GET | `/api/v1/audit?entity_id=` | admin | Audit trail |
| GET | `/health` | public | Liveness + DB readiness (503 if the DB is down) |

### How a request is processed
1. **`RequestContextMiddleware`** (plain ASGI, so streaming isn't buffered) assigns an `X-Request-ID`, adds security headers, and logs the method, path, status and duration (never query strings or bodies).
2. **CORS** allows only the configured origins (default: the Vite dev server).
3. **Dependencies** (`api/deps.py`):
   - `get_services`;
   - `public_rate_limit`: 30 requests per minute per IP and path, otherwise 429 with `Retry-After`;
   - `current_user`: Bearer JWT → `Principal(username, role, staff_id)`, otherwise 401;
   - `require_roles(...)` / `staff_only` / `admin_only`: otherwise 403.
4. **DTO validation:** Pydantic request models → `to_domain()`.
5. **Domain call** → domain object → **response DTO** (`TriageResponse.model_validate(assessment)` via `from_attributes`, or `XxxOut.from_domain(...)`).

### Live stream format (SSE, `routers/events.py`)
```
retry: 3000
event: ready
data: {}

event: alert
data: {"alert_id":"ALR-…","priority":"CRITICAL","status":"DISPATCHED",…}

: keep-alive            ← every 15 s when idle
```
Event types: `ready`, `alert`, `staff`, `resync`.
**Why SSE rather than WebSockets:** the traffic only goes server → client, SSE is plain HTTP that works through proxies, and it reconnects automatically. **Why read it with fetch rather than `EventSource`:** `EventSource` can't send an `Authorization` header, and a token in the URL would leak into logs.

### Serving the frontend (`main._mount_frontend`)
If `frontend/dist/index.html` exists, `/assets/*` is served as static files. Any other GET path returns the file if it exists inside `dist`, protected against path traversal, or else `index.html`, so React routes like `/staff` work on reload. API paths (`api/`, `docs`, `health`…) are never swallowed. Without a build, `/` returns a JSON hint.

---

## 12. Security model

| Threat | Control | Where |
|---|---|---|
| Reading patient data without logging in | All staff endpoints need a JWT. Public: triage, booking, request tracking (stage only, no personal or clinical details), login, the knowledge base and `/health`; none of them returns another patient's data | `deps.py` |
| Impersonation (v1: `{"staff_id":"D-01"}`) | Acknowledger = the token's `staff_id`; extra body fields → 422 | `routers/alerts.py`, `schemas.py` |
| Privilege escalation | Server-side role checks; clinicians may change only their own duty | `deps.py`, `routers/staff.py` |
| Password theft | **scrypt** (N=2¹⁴, r=8, p=1, 16-byte random salt), constant-time compare | `core/security.py` |
| User enumeration | Same message and same timing for unknown user and wrong password | `accounts.py` |
| Forged tokens | HS256 with secret; issuer `shtap`; requires `exp`, `sub`, `role`; `alg: none` rejected (tested) | `core/security.py` |
| Abuse of public endpoints | Sliding-window rate limit, bounded memory, keyed on the address nginx saw (`X-Forwarded-For` is trusted only from the proxy hop, §16) | `core/ratelimit.py`, `deploy/ovh/` |
| XSS / clickjacking | Strict CSP (`default-src 'self'`), `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`; React escapes output; XSS payload tested in browser | `middleware.py` |
| CSRF | Token in `sessionStorage` sent as a header, not a cookie → no CSRF surface | `AuthContext.tsx` |
| Insecure deployment | `TRIAGE_ENV=prod` refuses a weak secret, demo accounts or an in-memory DB | `config.py` |
| Repudiation | Append-only audit: logins, bookings, alert lifecycle, duty changes | `SqlAuditLog` |
| Data leakage | Logs: IDs, codes, levels, never symptom text (tested at INFO level); webhook: no free text | `triage_service.py`, `notifications.py` |

---

## 13. Configuration

All settings are environment variables (`app/core/config.py`; template in `.env.example`):

| Variable | Default | Meaning |
|---|---|---|
| `TRIAGE_ENV` | `dev` | `dev` / `test` / `prod` (prod refuses unsafe settings) |
| `TRIAGE_DATABASE_URL` | `sqlite+aiosqlite:///<repo>/triage.db` (absolute path to the repository root) | or `postgresql+asyncpg://…`; the Docker image uses `/srv/data/triage.db` |
| `TRIAGE_JWT_SECRET` | random per process | required (≥ 32 chars) in prod |
| `TRIAGE_JWT_TTL_MINUTES` | 480 | token lifetime (one shift) |
| `TRIAGE_SEED_DEMO` / `TRIAGE_DEMO_PASSWORD` | true / `demo1234` | demo roster and accounts (dev only) |
| `TRIAGE_PUBLIC_RATE_LIMIT` | 30 | requests/min/IP on public endpoints (0 = off) |
| `TRIAGE_CORS_ORIGINS` | `http://localhost:5173` | allowed browser origins |
| `TRIAGE_SEMANTIC_BACKEND` | `charngram` | `charngram` / `transformer` (HuggingFace) / `none` |
| `TRIAGE_SEMANTIC_THRESHOLD` | 0.64 / 0.97 (tuned, `docs/tuning.md`) | fuzzy-match cut-off |
| `TRIAGE_SPELLING` | `true` | one-edit typo correction towards lexicon stems (§7.3a); `false` only for ablations |
| `TRIAGE_TRANSFORMER_DIR` | empty (HF Hub cache) | folder with the MiniLM ONNX model and tokenizer; the HF Docker image sets `/srv/models/minilm` |
| `TRIAGE_REVIEW_CONFIDENCE` | 0.75 | below → nurse review |
| `TRIAGE_EMERGENCY_NUMBER` | `103 / 112` | shown to patients (Armenia) |
| `TRIAGE_ACK_TIMEOUT_CRITICAL/HIGH/NORMAL` | 60 / 300 / 1800 | seconds before escalation |
| `TRIAGE_ESCALATION_INTERVAL` | 5 | watchdog period (s) |
| `TRIAGE_ALERT_WEBHOOK_URL` | none | POST alerts to a pager/SMS bridge |
| `TRIAGE_MIN_CONTACT_ATTEMPTS` | `3` | Unanswered calls required before *could not reach the patient* |
| `TRIAGE_TELEGRAM_BOT_TOKEN` | none | Turns on Telegram paging for critical and high alerts |
| `TRIAGE_TELEGRAM_CHAT_IDS` | none | Optional hand-made mapping, `STAFF_ID=chat_id` pairs, e.g. `N-01=123456789`; a clinician's own *Connect Telegram* link takes precedence |
| `TRIAGE_TELEGRAM_BOT_USERNAME` | asked from Telegram | The bot's username for the connect link (saves one call at start-up) |
| `TRIAGE_TELEGRAM_POLL` | `true` | Fetch the bot's messages (needed for *Connect Telegram*); turn off when another process already reads them |
| `TRIAGE_PUBLIC_URL` | `http://localhost:8000` | Dashboard address used in Telegram pages |
| `TRIAGE_FRONTEND_DIST` | `frontend/dist` | built SPA location |
| `TRIAGE_LOG_LEVEL` | `INFO` | |

---

## 14. Frontend

### Stack
React 19, TypeScript (`strict` + `noUncheckedIndexedAccess`), Vite 6, React Router 7, **Material Plus** (Material Design 3 components on Base UI, re-themed in `brand.css`) for the staff screens and dialogs, our own native form controls (`components/form.tsx`) on the public forms, Tabler icons, and the Montserrat (headings), Inter (text) and Noto Sans Armenian fonts bundled locally (no CDN, so the CSP stays strict). Tests use Vitest 4 + Testing Library + jsdom. `npm audit` reports no known vulnerabilities (production and development dependencies).

### Pages
| Route | Page | Who |
|---|---|---|
| `/` | **Symptom checker**, under a red emergency bar (tap-to-call 103 / 112) that stays pinned with the header: over a full-width photograph, the headline and three numbered steps beside the form card (text, examples, optional patient details) and one button, *Check urgency*. Below: example messages, the five urgency levels as cards, and a section for clinics. On phones and tablets the photograph becomes a banner above the headline, so text never sits on it. The result opens in a dialog (full screen on phones) showing the patient's message with the understood words highlighted. From there, *Request appointment* asks for name and phone and sends the checked text through the booking router, which may intercept it; the outcome replaces the result in the same dialog. "Show last result" reopens it after closing. A booking outcome shows the request's reference (`BKG-…`), remembered on that device; *Check my request* in the header opens a dialog that shows the request's stages by that reference (`POST /bookings/track`, refreshed every 20 s while it is still moving). No language switch: the server detects the language from the text (any alphabet) and the result comes back in it; the form's own labels follow the browser language | everyone |
| `/login` | Staff sign-in, plus demo accounts | staff |
| `/staff` | **Alert queue**: live badge; summary tiles; views (Waiting / In progress / Mine / All). Taking a request moves the view to *In progress*, scrolls to the card, highlights it and moves the keyboard focus to it; every action (taken, unanswered call, closed, failed) answers with a message, and the closing message has a *View* link to the closed card. Waiting alerts sit in **priority lanes** (Critical → High → Normal), each saying what to do and how fast, and are **numbered** in the order to handle them (priority, then oldest first). Cards show only what is needed to act (who, phone, what to do, their words, one status line such as "Moved up to Dr. L. Sargsyan · reminded 2×"); codes and history are under *Details*. Side panel **Who gets alerts**: the on-call chain as steps 1 → 2 → 3 with who is on shift, a switch for your own shift, and the time limits | staff |
| `/knowledge` | Concepts table (search, term language, acuity bars) and rules list | everyone |
| `/audit` | Audit log with filter | admin |

### Data flow
* **`api/client.ts`**: one `request()` function adds `/api/v1`, the JSON headers and the Bearer token. A 401 with a token ends the session. Errors become readable messages: a 422 names the field ("Age: …"), a 429 says "Too many requests", a network failure says "Cannot reach the server".
* **`auth/AuthContext.tsx`**: the session (`token`, `user`, `expiresAt`) lives in `sessionStorage`, so it's cleared when the tab closes (shared ward PCs). The token is handed to the API client **synchronously** when the session is read. This fixes a bug found by the browser tests: React runs child effects *before* parent effects, so on a page reload the dashboard's live stream connected *before* the token was configured, got a 401, and logged the doctor out. A unit test covers this.
* **`hooks/useLiveAlerts.ts`**: loads a REST snapshot of alerts and roster at once, opens the SSE stream, and loads the snapshot again on every `ready` event (first connect *and* every reconnect). It then merges each `alert`/`staff` event into a `Map`, and reloads on `resync`. Alerts that arrive live are marked *fresh* (highlight + toast). The order matches the server: open first, then by priority, then oldest first.
* **`api/sse.ts`**: a small spec-compliant parser (handles split chunks, multi-line data, comments, CRLF) plus a reconnect loop with exponential back-off (2 s → 30 s). The server sends a keep-alive every 15 s, so a **watchdog** reconnects when nothing arrives for 45 s: a socket that looks open after a laptop wakes up is not shown as *Live*.
* **When the stream is down**, `useLiveAlerts` loads the list over plain HTTP at once and every 30 s until the stream is back, so a blocked `/events` still shows the queue. The dashboard shows a loading state until the first list arrives (not "no alerts") and says plainly when the live connection is down. Open alerts that arrived during a reconnect are announced as new.
* **Guards on the patient page:** a second Enter or click cannot send a booking twice; changing the text or any patient detail after a check makes the result a previous one, so booking needs a new check; errors are shown in the page's language. On the dashboard, an acknowledgement another clinician won says who took it ("Already taken by …") and leaves the view where it was.
* **`ErrorBoundary`**: a crash in a page or in the header shows the emergency numbers and a reload button instead of a blank page.

### Design and accessibility
* A clinic-website look (`brand.css`): a cool light page with white cards, Montserrat headings over Inter text, a photograph of medical instruments behind the landing hero and the sign-in page (generated by the authors), and coral and blue accent shapes used only as decoration. Brand blue (`#2563EB`, 5.2:1 with white) is for actions and links; red is kept for urgency (the emergency bar, P1). The urgency colours red/orange/yellow/green/blue are otherwise used only for priority. Light and dark mode follow the OS, with a manual toggle.
* **Accessibility:** the browser tests run the automated **axe-core** checks [21] for WCAG 2.0 level A and AA (axe tags `wcag2a`, `wcag2aa`) on the main pages, in both colour schemes, and fail on any serious or critical violation; none is reported. WCAG 2.1 [20] keeps these criteria and adds others that were not checked automatically. That is the evidence; no manual screen-reader testing was done. Fixes made to pass:
  - darker "dimmed" text;
  - explicit badge colours (white on orange failed);
  - accessible names on controls;
  - the closed mobile menu is removed from the DOM;
  - status colours (overdue, unassigned, handled) adapt to the colour scheme, and acknowledged alerts are muted by background, not by fading the text (opacity failed contrast); a dedicated test puts every alert state on screen before scanning;
  - no sideways scrolling from 360 to 1920 px.
* The patient UI is translated into all 3 languages, including error messages, accessible labels, the 404 page, and the header and footer visitors see. `<html lang>` and the tab title follow each page (`usePageMeta`). The form follows the browser language; the result follows the language the symptoms were written in, including the modifier tags ("отдаёт · сильно"). Clinical advice comes already localised from the server.
* **Header:** visitors see only the logo, "Shtap", *Check my request* and *Staff sign in*. Navigation, server status and the account menu appear once staff sign in. The knowledge base and the dark-mode toggle are in the footer.

### Dev vs prod
* **Dev:** `npm run dev` on :5173, with the Vite proxy forwarding `/api` and `/health` to :8000.
* **Prod:** `npm run build` → `frontend/dist`, served by FastAPI. The Docker image builds it in a Node stage.

---

## 15. Testing and evaluation

### The test pyramid

| Suite | Count | What it proves | Run |
|---|---:|---|---|
| `test_cross_lingual.py` | 625 | Every vignette (dev corpora and the adversarial regression set) in hy/ru/en reaches the expected level and codes; **same level in all 3 languages**; admin messages produce no findings; held-out file unchanged (SHA-256) and not overlapping dev; scenario IDs unique | `make test` |
| `test_romanized.py` | 182 | Romanized Armenian / Russian: each of 62 inputs gives the native-script language, findings and priority; English (dev corpora) stays English; spelling gate, ties, short text; transliteration and pattern widening | |
| `test_nlp.py` | 149 | Normaliser, language ID, negation (all scopes, pseudo, safety bias, **negated lists**, relative clauses, resolved symptoms, a cue inside another finding's phrase), **family history** (a relative's heart attack or stroke is history, a recent one or a spouse's symptom is not), proximity, modifiers, temperature, demographics (incl. infant ages in weeks and months, Russian «у + genitive»), temporality (incl. the reach of "history of"), **risk context** read from anywhere in the message, semantic guards and false matches | |
| `test_orchestration.py` | 63 | Router table, responder selection, priority queue, dispatch, escalation, unassigned retry, **crash recovery**, **ack-vs-dispatch race**, **closing the loop** (attempts, outcomes, the never-closed-silently rules, metrics), **Telegram paging** (no patient details, token never in an error), event bus, booking interception, request progress by reference, **booking + alert atomicity** | |
| `test_api.py` | 47 | HTTP contract, auth, roles, rate limit, SPA fallback, prod config refusal, booking → alert → ack, contact details reaching staff, request tracking by reference, patient details named by fired rules, SSE, alert policy, SNOMED IS-A in the knowledge API | |
| `test_inference.py` | 39 | Scoring, burden cap, context cap, safety floors, demographic/comorbidity/temperature rules, demographics merge, **conflicting patient details** held for review, **SNOMED subsumption rule** (haemoptysis + fainting → P1 in 3 languages) | |
| `test_knowledge_base.py` | 40 | Verhoeff (short and long format), ontology↔lexicon↔rules integrity, **SNOMED hierarchy** (release FSNs, under Clinical finding, transitive closure, subsumption, ECL expansion and its errors), fail-fast on broken YAML or FSN drift | |
| `test_rule_coverage.py` | 103 | **Every rule fires** on one plain trigger input (102 rules), and a rule added without a trigger fails (before, 13 of 85 rules fired on no corpus input) | |
| `test_spelling.py` | 38 | Typo layer: the one-edit rules, stems taken from the patterns, English and Russian typos corrected, look-alikes left alone ("fewer", "breeding", "painting", «кровать»), urgency kept despite a typo, evidence and highlight point at what was typed, ordinary messages in 3 languages give no findings, no clean development sentence rewritten, the ablation switch | |
| `test_clinical_probe.py` | 104 | **Fourth review** (lexicon 2.7): 74 emergencies and ordinary messages in a clinician's wording stay in their acceptable range in 3 languages and Latin letters; look-alikes stay unmatched ("a fit of laughter", "fever not responding to paracetamol"); "it hasn't stopped bleeding" is still read; every probe whose range is P1–P2 is intercepted | |
| `test_modifier_labels.py` | 1 | Every lexicon modifier has a patient-facing label in Armenian, Russian and English | |
| `test_clinician_review.py` | 28 | The physician rating kit: 25 cases per sheet, no scenario id or author level leaks, the code key round-trips, weighted κ against hand-computed examples, invalid rating files refused | |
| `test_repvig.py` | 14 | RepVig benchmark: the data file is frozen (SHA-256), 45 cases with the physicians' levels, the blind result is consistent, age and sex read only from "28F"-style forms (not "I'm 21" or a height), the archived post parser, the exact interval; with the posts fetched, every text matches its hash and both emergencies stay intercepted | `make repvig` |
| `test_real_wording.py` | 41 | Real patients' wording (lexicon 2.8): lumps, missed or irregular periods, lung pain, heart rhythm, misspelt diarrhoea, animal-tooth injuries in 3 languages; puzzlement, a numb lip, similes, "not anything", "tried", "baby bump" and "period pain" stay unmatched; new concepts are P4; dictionary words are never corrected | |
| `test_highlights.py` | 21 | Offsets survive normalisation on every corpus sentence; highlights for present / negated / past / approximate findings, Armenian proximity matches and romanized text, never overlapping; "nothing recognised" gives no verdict and no self-care advice | |
| `test_security.py` | 17 | SQLi/XSS/template/null-byte/RTL/emoji input, oversized and malformed requests, CORS, `alg:none` JWT, privilege checks, no text in logs, **fuzzing with 4,500 random strings** | |
| `test_transformer.py` | 9 | HuggingFace backend (int8 ONNX, no PyTorch) loads, cross-lingual similarity, polarity guard, same decisions, **default threshold is the tuned one** (skipped if `make install-ml` was not run) | |
| `test_tuning.py` | 3 | Probes really exercise the fuzzy layer (the lexicon misses them), no held-out sentence is used, **char-trigram default is the tuned threshold** | |
| `test_suggested_phrases.py` | 90 | Lay phrasings suggested by an LLM and reviewed before use (lexicon 2.4): each is recognised, severe forms are urgent, look-alikes do not match, "can't" is not a negation cue; one recorded known gap is marked `xfail` | |
| `test_llm_comparison.py` | 14 | The ChatGPT comparison's saved files: each saved prompt is what the script builds, prompts carry no labels (blind), the answer key matches, every batch has both runs | |
| `test_external_benchmark.py` | 6 | External benchmark file unchanged (SHA-256), 45 vignettes with 15 per gold level in 3 languages, only age and sex in the form, the mapping in the file is the script's, comparator totals match the public datasets, no overlap with any development data, the report states its protocol. **Never asserts a score** | |
| `test_manage_staff.py` | 15 | A real clinic's team from an empty database: added clinician signs in and receives the page, starts off shift, invalid input and duplicates refused with nothing half-created, password rules, generated passwords, password change, deactivation blocks sign-in and ends the shift, audit trail | |
| `test_telegram_links.py` | 18 | Connect Telegram: a fresh code links the chat; only its hash is stored; it works once, a new code cancels the previous one, an expired one is refused; other messages get an explanation, groups and empty messages are ignored; `/stop` unlinks every clinician on that chat and *Disconnect* says goodbye; a clinician's own link wins over the hand-made mapping and pages go there; unknown staff get no code; a failing reply does not break linking; Bot API errors never show the token; the poller confirms what it handled and starts only when wanted; the status, connect and disconnect endpoints | |
| `test_logsafety.py` | 4 | Without the filter httpx would log the token (why it exists); with it no log line contains the token, from any library; ordinary messages are untouched; a `/start` queued while Shtap was down gets no reply | |
| `test_proxy_headers.py` | 5 | Behind nginx with the trusted proxies `deploy.sh` uses, a forged `X-Forwarded-For` does not escape the rate limit, each real client has its own limit, and without the fix a forged header would bypass it | |
| `test_telegram_setup.py` | 5 | The setup helper lists only private chats that pressed Start, explains what to do when nobody has, sends a test page with no patient details, and never shows the token, even when Telegram refuses it | |
| **Backend total (pytest)** | **1,681** | 1,672 without the optional HuggingFace tests; 1,680 pass and the one recorded gap is `xfail`; branch coverage 96.5% | `make test` |
| `frontend/**/*.test.ts(x)` (Vitest, 16 files) | 77 | SSE parser and its 45 s watchdog, HTTP fallback while the stream is down, error mapping, sort order, result card, deadline ring, alert ownership, a lost acknowledgement race, loading and offline states, closing the loop on a card, Connect Telegram dialog, the public form controls (labels, help and errors read with the field, loading button, chips), no double booking, a changed detail needs a new check, errors in the page's language, error boundary, page titles and `<html lang>`, colour scheme, infant age wording, localised reasoning panel and tracker, login flow (error cleared by a demo account), **auth-on-reload regression** | `make test-frontend` |
| `tests/e2e/` (Playwright) | 106 | Every page and flow in a **real browser**: all levels, examples, languages (romanized input included), booking outcomes, a changed detail needing a new check, request tracking, login/logout/roles, live alerts + toast, the view following a taken request and a message after every action, **real escalation**, nobody-on-duty, reconnect, the queue loading without the live stream, a lost race explained, two doctors, closing the loop, audit, knowledge base, header links and the phone menu, page chrome, errors and the 404 page in the visitor's language, a title per page, no overflow at 6 widths, **axe accessibility** light/dark | `make e2e` |
| `scripts/load_test.py` | — | 550 concurrent requests + 10 live dashboards: 0 errors, every alert delivered to every dashboard, 4 simultaneous acks → exactly one winner | `make load-test` |

Coverage gate: **≥ 90% branch coverage** (currently 96.5%). The full suite, browser tests and load test also passed against **Docker + PostgreSQL**.

### Evaluation methodology (`scripts/evaluate.py`, `docs/evaluation.md`)
* **Development corpus** (71 vignettes × 3 languages = 213 cases) was used for building and tuning, so 100% here measures *fit* only.
* **Held-out corpus** (25 × 3 = 75 cases):
  - written before the v2 changes, but committed together with the v2 lexicon (commit `5fd5972`; the earlier history was squashed, so git cannot show it was frozen first);
  - checksum-guarded by a test;
  - its sentences never fed the similarity thresholds, but it **shaped the lexicon** (third review, REPORT §6.14): v1 was scored on it, the development corpus was written to cover the phenomena behind v1's failures, and the v2 lexicon has 16 patterns that match held-out wording no development sentence contained ("торчит кость", "inhaler isn't helping", "going down to the groin", "won't stop"). So the held-out figures measure fit to wording the authors had seen, and the v1 → v2 gain is optimistic. The figure for generalisation is the external blind benchmark (below); a new held-out set written outside the project would settle it;
  - deliberately **not** a pass/fail test, so nobody is tempted to tune to it.
* **Metrics:** agreement with the reference level, with a **95% CI from resampling whole vignettes** (a cluster bootstrap [22]: the three language versions of one vignette are not independent, so a per-input Wilson interval would be too narrow), **under-triage** (the safety-critical error), over-triage, **urgent sensitivity** (reference P1–P2) and **P1 sensitivity** (exactly P1, told to call an ambulance), **linearly weighted Cohen's κ** [23] (an ordinal scale) and cross-lingual invariance. When every bootstrap resample gives the same value (36/36), the report falls back to an exact Clopper–Pearson interval (73.5–100%) instead of printing "100–100%".
* **Robustness to one typo** (evaluation §8): each input gets one swap of the two middle letters of its longest word. With the typo layer (§7.3a) 73/75 held-out inputs keep their level and none drops from P1–P2; without it 52/75 (22 lowered, 16 from P1–P2). Development: 212/213 vs 164/213.
* **Comparisons:** a keyword baseline, the engine without the semantic fallback (ablation, labelled "no fuzzy fallback" in the tables), and the engine with HuggingFace.

The tables below are the **blind run** (commit `07d3fe2`). Two of its errors were fixed afterwards and disclosed: the Russian infant age and "isn't drinking" (REPORT §6.9). The current code gives 63/75 (9 under, 36/36 urgent flagged, 12/15 exactly P1, 25/25 consistent across languages), which is not blind for those two vignettes. `docs/evaluation.md` always shows the current run and pins the blind figure in its Setup and §9.

| Held-out (blind run): 25 vignettes × 3 = 75 inputs | Agree | 95% CI (vignette bootstrap) | Under | Over | Urgent P1/P2 flagged | κw |
|---|---:|---:|---:|---:|---:|---:|
| **Default engine** | **61/75** | 66.7–94.7% | 11 | 3 | 35/36 | 0.87 |
| Ablation: no fuzzy fallback | 61/75 | 66.7–94.7% | 11 | 3 | 35/36 | 0.87 |
| Engine + HuggingFace MiniLM | 60/75 | 65.3–93.3% | 10 | 5 | 35/36 | 0.85 |
| v1 (before this work) | 32/75 | — | 38 | 5 | — | — |
| Keyword baseline | 17/75 | 10.7–36.0% | 53 | 5 | 11/36 | 0.15 |

* **By language:** hy 21/25, ru 20/25, en 20/25. **23/25** vignettes get the same priority in all three languages; **19/25** are correct in all three.
* **What actually happened to the bookings** (the router's real action vs the action the reference level implies). 58/75 match. The other 17:

| Reference implies → router did | Inputs | Why |
|---|---:|---|
| intercept + CRITICAL → intercept + HIGH call-back | 3 | heart-attack self-report predicted P2 (disputed label) |
| intercept + HIGH → **standard slot** | 1 | Russian infant-age phrasing not parsed: **the one missed interception** |
| same-day slot → standard slot | 1 | English "isn't drinking" not recognised |
| same-day slot → intercept + HIGH | 3 | renal colic over-triaged: unnecessary interception |
| standard slot → routine slot | 5 | back/knee pain predicted P5 (disputed boundary) |
| standard slot → **hold for nurse review** | 1 | Armenian «գոտկատեղս» (lower back) not in the lexicon, so nothing was recognised |
| routine slot → **hold for nurse review** | 3 | "past history only": priority correct, but there's no current symptom, so the request is held by design |

* **Backends:** the char-n-gram fallback changes no held-out result (the ablation is identical). The HuggingFace variant differs on 2 inputs, and both differences are false matches: back pain P5→P3, which happens to remove one under-triage, and a mild rash P5→P3. Its "one fewer under-triage" is therefore not a real improvement. Runtime in the blind run: the default engine took about 1.3 ms p50 per input and the PyTorch HuggingFace variant about 6–7 ms, plus a ~470 MB model and a 3–5 s load. With the current code (typo layer included) the default engine takes 2.3 ms p50 per input and MiniLM on the int8 ONNX runtime 4.1 ms; the model is 118 MB and start-up takes 0.9 s. At its re-tuned threshold MiniLM agrees on 63/75, with no held-out input where the three variants differ (evaluation §5). Exact figures of the last run: `docs/evaluation.md` §6.
* **Disputed labels** (kept as frozen and discussed separately): the MI self-report (labelled P1, but ESI puts suspected ACS at level 2, which is the engine's output) and the back/knee pain P4-vs-P5 boundary.
* Full tables, every disagreement, environment and reproduction commands: [`docs/evaluation.md`](evaluation.md).

### External benchmark (`scripts/external_benchmark.py`, `docs/external-benchmark.md`)
* **Cases nobody in the project wrote:** the 45 vignettes of Semigran et al. (BMJ 2015), compiled and labelled by physicians (15 emergency, 15 non-emergency care, 15 self-care), in the lay English of Schmieding et al. (JMIR 2021, CC BY 4.0), verbatim. Russian and Armenian were machine-translated by a model instance with no access to the code; not yet reviewed by native speakers.
* **Protocol frozen with the file before the single run** (`tests/data/external_semigran45.yaml`, SHA-256 in `tests/test_external_benchmark.py`): text + age + sex; P1–P2 → emergency, P3–P4 → non-emergency care, P5 → self-care; 3-level accuracy, emergency sensitivity/specificity, the router's action on emergencies; cluster-bootstrap CIs.
* **Comparators** from public CC BY datasets on the same vignettes: 22 symptom checker apps in 2020 (Zenodo 6054093) and 91 laypeople (Zenodo 4454538). `make external-check` re-downloads the appendix and both datasets and checks every English text, gold level and count.
* **Result:** 59% of 135 inputs correct (CI 47–72%; English 60%), vs 53% for the apps and 61% for the laypeople. Best of the three on non-emergency cases (82%); **weakest on emergencies** (53% recognised, vs 57% and 67%). 8/45 emergency inputs got an ordinary appointment: suspected DVT after a hospital stay, fever after malaria-area travel, an older man's cough with fever. Two parsing errors surfaced ("with a history of asthma has shortness of breath" read as past breathlessness; «нос не дышит» read as not breathing) and one over-triage (lip swelling after a bee sting fires the angioedema red flag despite normal breathing). This blind run is the result to quote; a frozen copy is `docs/external-benchmark-blind.md`.
* **After the run** (REPORT §6.11, lexicon 2.3, rules r5, subset 2.2) every real gap was fixed and tested on 19 new development vignettes in our own words, never on the external sentences. Re-run on the same vignettes (**not blind**): 76% correct, 80% of emergencies recognised, 0/45 emergencies booked unalerted, 45/45 consistent across languages; held-out unchanged at 63/75. Left as deliberate: renal colic P3, an older man's chest infection P3 (CRB-65 = 1), fever with rash in a child P3, lip swelling after a sting P2, symptomatic self-care cases P4.

---

## 16. Tooling

### Makefile
| Target | Does |
|---|---|
| `install` / `install-ml` / `install-e2e` | venv + npm / HuggingFace backend (ONNX Runtime + tokenizers, no PyTorch) / Playwright + Chromium |
| `run` / `dev` | build + serve on :8000 / hot reload (:8000 + :5173) |
| `test`, `test-frontend`, `coverage` | unit tests |
| `lint`, `typecheck` | ruff + ESLint / mypy + tsc |
| `e2e`, `load-test` | 106 browser tests / concurrency test (each starts its own server) |
| `evaluate` | regenerates `docs/evaluation.md` and `docs/external-benchmark.md` |
| `benchmark` / `external-check` | regenerates `docs/external-benchmark.md` / re-downloads its public sources and checks the data file (network) |
| `tune` | regenerates `docs/tuning.md` (semantic thresholds, development data only) |
| `snomed-check` | compares the subset and its hierarchy with the SNOMED CT International Edition (network) |
| `check` / `check-all` | fast checks / **everything** |
| `docker`, `docker-hf`, `compose` | single image / the same with the HuggingFace model baked in / API + PostgreSQL |
| `deploy` | build and run the public demo on the server (`deploy/ovh/deploy.sh`, below) |
| `screenshots` | re-capture `docs/screenshots/*.png` in a real browser, on a throw-away server with demo data only (`scripts/screenshots.py`) |
| `frontend`, `clean` | build the React app / remove build output, caches and the local DB |

### CI/CD (`.github/workflows/ci.yml`), on every push to `main` and every pull request
1. **backend**: ruff, mypy, pytest with the coverage gate (every skipped test is listed with its reason), evaluation report (uploaded as an artifact). Python packages are installed at the versions in `constraints.txt`, the same as in the image.
2. **frontend**: ESLint, tsc, Vitest, build.
3. **e2e**: Playwright browser tests (106) and the load test. In CI a missing Playwright or frontend build fails the job; locally it skips the browser tests.
4. **docker**: image build, plus the HuggingFace image (`SEMANTIC_BACKEND=transformer`), which is run with no network and must answer with the transformer backend.
5. **deploy** (continuous deployment): only on `main` (a merged pull request, or *Run workflow* in the Actions tab) and only after jobs 1–4 pass. It defines the `ovh` SSH alias on the runner from secrets of the GitHub environment `production` (a key used only by CI, the server's pinned host key) and runs `make deploy`, the same script as from a laptop. Pull requests never deploy, and GitHub gives no secrets to runs started from forks. Deploys run one at a time; without the secrets the job is skipped with a notice. Setup: README → Deployment.

### Docker
* `Dockerfile` is multi-stage: `node:24-alpine` builds the SPA, then `python:3.13-slim` runs the app as a **non-root** user, with a health check and `--proxy-headers`.
* Build argument `SEMANTIC_BACKEND` (default `charngram`). Both variants install their packages with `-c constraints.txt`, so a rebuild gets exactly the tested versions. With `transformer` the build installs `requirements-ml.txt` and copies the pinned MiniLM int8 ONNX model into `/srv/models/minilm`, so the container works offline. `SHTAP_SEMANTIC_BACKEND=transformer make deploy` does the same on the server.
* `docker-compose.yml` adds PostgreSQL 17 with a volume and a health check. The port and test timers can be overridden with env vars (`SHTAP_PORT`, `TRIAGE_ACK_TIMEOUT_*`).

### Public demo deployment (OVH)
The demo is live at **https://shtap.doq.am**: one Docker container on an OVH VPS, behind nginx with a Let's Encrypt certificate. DNS is a Cloudflare A record in *DNS only* mode (not proxied), so TLS ends at nginx on the server. `make deploy` runs `deploy/ovh/deploy.sh`, which is safe to re-run:

1. **Upload:** `rsync` the source to `/opt/shtap/src`, without `.git`, `.env*`, local databases, `node_modules`, caches and screenshots.
2. **Secret:** on the first run, the JWT signing secret is generated **on the server** (`shtap.env`, mode 600) and never leaves it.
3. **Build and replace:** keep the live image as `shtap:previous`, build the new one on the server and replace the `shtap` container. The container listens on `127.0.0.1` only, so nginx is the sole way in; the SQLite database lives in the `shtap-data` volume and survives redeploys. The script waits for `/health`; if it never answers, it prints the new container's logs, starts `shtap:previous` again and fails. Uvicorn trusts `X-Forwarded-For` only from the proxy hop (`127.0.0.1` and Docker's bridge network, `TRUSTED_PROXIES`), so the rate limit keys on the address nginx saw, not on one the visitor wrote (`tests/test_proxy_headers.py`).
4. **nginx and certificate, if missing:** install the site from `deploy/ovh/nginx-shtap.conf` (reverse proxy that sets `X-Forwarded-For` to the client address and hides its version; the SSE location is unbuffered with a 1 h read timeout) and request a certificate of its own with `certbot --nginx` (HTTP → HTTPS redirect). Nothing else on the server is touched.
5. **Check:** `GET https://shtap.doq.am/health` over HTTPS.

The live site runs in **demo mode on purpose** (`TRIAGE_ENV=dev`, demo roster and the public demo accounts from §2), so the jury can sign in. A real deployment would set `TRIAGE_ENV=prod`, which refuses demo accounts and weak secrets (§12), and use PostgreSQL (`docker-compose.yml`).

---

## 17. Known limitations

* **Clinical validity:** the reference labels were assigned by the authors, not by clinicians, and all corpora were written by the authors themselves. The evaluation therefore measures **agreement with the authors' labels on held-out vignettes** whose wording partly shaped the lexicon (§15), not clinical accuracy; the external blind benchmark is the generalisation figure. A real validation needs clinician-labelled data with inter-rater agreement. Software of this kind would likely fall under medical-device regulation; no regulatory classification has been assessed for this prototype.
* **Language coverage:**
  - romanized Armenian and Russian ("glukhs cavum e", "bolit golova") **are** handled (`app/nlp/romanized.py`, §7.2a), and all 62/62 development inputs get the native-script language, findings and priority. That is measured only on a development set the authors wrote while building it; there is no held-out romanized corpus, and real romanization varies more than these sentences;
  - the held-out set's two real phrasing gaps (a Russian possessive infant age, which caused the one missed interception, and English "isn't drinking") are fixed (REPORT §6.9), but other unanticipated phrasings will exist;
  - hedging ("maybe a fever") is treated as present, which is conservative;
  - typos: the typo layer corrects one swapped, missing or extra letter in a word of 5+ letters, not a wrong letter, two errors in one word or a typo in a very short stem (Armenian «փսխ», three letters); the fuzzy fallback catches some of the rest, and an urgent level resting on a fuzzy match goes to a nurse.
* **Schema migrations:** the schema is created with `create_all`. Changing a model requires a fresh DB; production would use Alembic migrations.
* **Single process:** the event bus, rate limiter and dispatch queue live in one process. The scaling path is Redis pub/sub or PostgreSQL LISTEN/NOTIFY, Redis, and a `SELECT … FOR UPDATE SKIP LOCKED` worker. All three sit behind interfaces already.
* **Tokens** can't be revoked before they expire (8 h). The production answer is hospital SSO (OIDC).
* **Patient identity** isn't verified on public bookings (a risk of fake urgent bookings). The production answer is SMS verification or the hospital patient portal, while emergency advice stays instant.
* **SNOMED CT** is a subset of 83 concepts, checked against the International Edition with their IS-A hierarchy (§6.1). It is not the full terminology. Production needs a SNOMED CT licence, ideally with live queries to a licensed terminology server.
* **Browsers:** automated tests run in Chromium only.

---

## 18. Glossary

| Term | Meaning |
|---|---|
| **SNOMED CT** | The international clinical terminology; every concept has a numeric ID |
| **SCTID** | SNOMED CT identifier, e.g. `29857009` = Chest pain |
| **FSN** | Fully Specified Name, e.g. "Chest pain (finding)"; the part in brackets is the *semantic tag* |
| **Verhoeff** | Check-digit algorithm used in SCTIDs; catches typing errors |
| **Triage** | Sorting patients by urgency |
| **MTS / ESI** | Manchester Triage System / Emergency Severity Index: standard triage scales the rules paraphrase |
| **Under-triage** | Rating a case *less* urgent than it is (dangerous); **over-triage** is the reverse (costly) |
| **Safety floor** | A rule's minimum urgency; can only raise the level |
| **NegEx** | A classic rule-based negation-detection algorithm, adapted here to 3 languages |
| **Pseudo-negation** | A negation word that doesn't negate ("doesn't go away") |
| **Proximity matcher** | Two stems in any order within N tokens of each other in one clause |
| **Stem** | A word root pattern covering inflections (`бол\w*` → боль, болит, болями) |
| **Semantic fallback** | The step that matches what the lexicon missed by similarity. Its default backend is character n-grams, so it is also called the *fuzzy fallback*; the alternative backend is HuggingFace MiniLM |
| **TF-IDF / cosine** | A text-similarity measure used by the semantic fallback |
| **Sentence embedding** | A vector representation of a phrase from a neural model (HuggingFace MiniLM) |
| **SSE** | Server-Sent Events: a one-way live stream over HTTP |
| **JWT** | JSON Web Token: a signed token holding the user's identity and role |
| **Optimistic locking** | Detect conflicting writes with a version number instead of holding locks |
| **Composition root** | The one place where concrete implementations are wired together |
| **Port / adapter** | Interface the core depends on / concrete implementation (here: repositories) |
| **Cluster bootstrap** | Confidence interval computed by resampling whole groups (here: a vignette with its 3 language versions), because inputs within a group are not independent |
| **Weighted Cohen's κ** | Agreement between two ordinal ratings, corrected for chance |
| **WCAG AA** | Web accessibility standard level (e.g. text contrast ≥ 4.5:1) |
| **E2E** | End-to-end test: drives the real app in a real browser |

---

## 19. References

Clinical and terminology sources informed the rules and vocabulary. They are **paraphrased, not reproduced**, and the thresholds and routing are Shtap's own (see §6.3). Numbers in square brackets in the text refer to this list, which is numbered separately from the list in [REPORT.md](REPORT.md): [n] here and [n] there are not the same source.

**Terminology**

1. SNOMED International. SNOMED CT International Edition. London: SNOMED International. https://www.snomed.org/ (used in §6.1). The 79-concept subset was curated by hand, then every concept was checked against the 2026-07-01 International Edition through the HL7 FHIR terminology server https://tx.fhir.org/r4 (`scripts/snomed_sync.py`), which also supplied the IS-A hierarchy. Production use requires a licence.

**Clinical NLP**

2. Chapman WW, Bridewell W, Hanbury P, Cooper GF, Buchanan BG. A simple algorithm for identifying negated findings and diseases in discharge summaries. J Biomed Inform 2001;34(5):301–310. (NegEx; §7.5)
3. Harkema H, Dowling JN, Thornblade T, Chapman WW. ConText: an algorithm for determining negation, experiencer, and temporal status from clinical reports. J Biomed Inform 2009;42(5):839–851. (§7.5, §7.7)
4. Reimers N, Gurevych I. Making monolingual sentence embeddings multilingual using knowledge distillation. In: Proceedings of EMNLP 2020. ACL; 2020:4512–4525. Model used: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (Hugging Face), int8 ONNX export `onnx/model_quint8_avx2.onnx`, revision `e8f8c21`. (§7.6)

**Triage scales**

5. Manchester Triage Group; Mackway-Jones K, Marsden J, Windle J, editors. Emergency Triage. 3rd ed. Chichester: Wiley-Blackwell; 2014.
6. Gilboy N, Tanabe P, Travers D, Rosenau AM. Emergency Severity Index (ESI): A Triage Tool for Emergency Department Care, Version 4. Implementation Handbook 2012 Edition. AHRQ Publication No. 12-0014. Rockville, MD: AHRQ; 2011.

**Clinical guidelines and scores** (used in the rule rationales, §6.3)

7. NICE. Sepsis: recognition, diagnosis and early management (NG51). London: NICE; 2016. https://www.nice.org.uk/guidance/ng51
8. NICE. Fever in under 5s: assessment and initial management (NG143). London: NICE; 2019. https://www.nice.org.uk/guidance/ng143
9. NICE. Head injury: assessment and early management (CG176), 2014; replaced by NG232, 2023. https://www.nice.org.uk/guidance/ng232
10. NICE. Diarrhoea and vomiting caused by gastroenteritis in under 5s: diagnosis and management (CG84). London: NICE; 2009. https://www.nice.org.uk/guidance/cg84
11. Byrne RA, Rossello X, Coughlan JJ, et al. 2023 ESC Guidelines for the management of acute coronary syndromes. Eur Heart J 2023;44(38):3720–3826.
12. Kothari RU, Pancioli A, Liu T, Brott T, Broderick J. Cincinnati Prehospital Stroke Scale: reproducibility and validity. Ann Emerg Med 1999;33(4):373–378. (Basis of the FAST signs.)
13. Aroor S, Singh R, Goldstein LB. BE-FAST (Balance, Eyes, Face, Arm, Speech, Time): reducing the proportion of strokes missed using the FAST mnemonic. Stroke 2017;48(2):479–481.
14. Cardona V, Ansotegui IJ, Ebisawa M, et al. World Allergy Organization anaphylaxis guidance 2020. World Allergy Organ J 2020;13(10):100472.
15. British Thoracic Society, SIGN. British guideline on the management of asthma (SIGN 158), 2019, revised 2024. Its acute-asthma section, which the rules use, remains current; diagnosis and chronic management are now covered by BTS/NICE/SIGN NG245 (2024). https://www.sign.ac.uk/our-guidelines/british-guideline-on-the-management-of-asthma/
16. Trinka E, Cock H, Hesdorffer D, et al. A definition and classification of status epilepticus: report of the ILAE Task Force on Classification of Status Epilepticus. Epilepsia 2015;56(10):1515–1523.
17. Blatchford O, Murray WR, Blatchford M. A risk score to predict need for treatment for upper-gastrointestinal haemorrhage. Lancet 2000;356(9238):1318–1321.
18. World Health Organization. WHO recommendations for the prevention and treatment of postpartum haemorrhage. Geneva: WHO; 2012. https://www.who.int/publications/i/item/9789241548502

**Methods and standards**

19. Verhoeff J. Error Detecting Decimal Codes. Mathematical Centre Tracts 29. Amsterdam: Mathematisch Centrum; 1969. (SCTID check digit; §6.1)
20. W3C. Web Content Accessibility Guidelines (WCAG) 2.1. W3C Recommendation; 2018. https://www.w3.org/TR/WCAG21/ (§14)
21. Deque Systems. axe-core: accessibility engine for automated web UI testing, version 4.14. https://github.com/dequelabs/axe-core (rule set run by the browser tests; §14)
22. Efron B, Tibshirani RJ. An Introduction to the Bootstrap. New York: Chapman & Hall; 1993. (Bootstrap confidence intervals, resampled here by vignette; §15)
23. Cohen J. Weighted kappa: nominal scale agreement with provision for scaled disagreement or partial credit. Psychol Bull 1968;70(4):213–220. (§15)

**Added with rules r7** (§6.3)

24. NICE. Meningitis (bacterial) and meningococcal disease: recognition, diagnosis and management (NG240). London: NICE; 2024. https://www.nice.org.uk/guidance/ng240
25. NICE. Headaches in over 12s: diagnosis and management (CG150). London: NICE; 2012, updated 2021. https://www.nice.org.uk/guidance/cg150
26. NICE. Self-harm: assessment, management and preventing recurrence (NG225). London: NICE; 2022. https://www.nice.org.uk/guidance/ng225

**Added with rules r8** (§6.3)

27. Rogers AM, Hermann LK, Booher AM, et al. Sensitivity of the aortic dissection detection risk score, a novel guideline-based tool for identification of acute aortic dissection at initial presentation: results from the International Registry of Acute Aortic Dissection. Circulation 2011;123(20):2213–2218.
28. Selius BA, Subedi R. Urinary retention in adults: diagnosis and initial management. Am Fam Physician 2008;77(5):643–650.
29. NHS Greater Glasgow and Clyde. Acute sore throat (paediatric clinical guideline). https://clinicalguidelines.scot.nhs.uk/nhsggc-paediatric-clinical-guidelines/nhsggc-guidelines/emergency-medicine/acute-sore-throat

---

*See also: [architecture.md](architecture.md) (diagrams), [adr/](adr/) (decision records), [evaluation.md](evaluation.md) (generated results), [defence-guide.md](defence-guide.md) (likely questions and answers).*
