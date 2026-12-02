# Shtap: Multilingual Clinical Triage

> *Shtap* (Armenian **շտապ**, "urgent", as in *շտապ օգնություն*, ambulance) reads symptoms in Armenian, Russian and English, and makes sure urgent ones never wait in the queue.

A clinical decision-support system that reads free-text symptom descriptions in **Armenian, Russian or English**, maps them to **SNOMED CT** concepts, assigns an explainable **5-level priority**, and runs an **automated priority router**: urgent appointment requests are intercepted and on-duty staff are alerted in real time, with escalation up the on-call chain.

```
"Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս, սառը քրտինք։ Ջերմություն չունեմ։"   (age 58, diabetic)

 P1 IMMEDIATE   score 100   (lang hy, ~3 ms)
  + 29857009   Chest pain (finding)          ← “կուրծքս ուժեղ ցավում” [radiating, severe]
  + 52613005   Excessive sweating (finding)  ← “քրտինք”
  - 386661006  Fever (finding)               negated by “չունեմ”
  Rules: CARDIO_ACS_SUSPECTED · CARDIO_RADIATING_CHEST_PAIN · CARDIO_CHEST_PAIN_COMORBID
  → Booking intercepted · CRITICAL alert → on-duty physician (live on the dashboard)
```

![Symptom checker](docs/screenshots/symptom-checker.png)
![Staff dashboard](docs/screenshots/staff-dashboard.png)

| | |
|---|---|
| **Backend** | Python 3.13 · FastAPI · SQLAlchemy 2 (async) · SQLite / PostgreSQL · JWT auth · Server-Sent Events |
| **Frontend** | React 19 · TypeScript (strict) · Vite · **Material Plus** (Material Design 3 components on Base UI; theme generated from the logo colour) · Tabler icons · Vitest + Testing Library · Playwright E2E |
| **NLP** | Deterministic regex-semantic extractor, trilingual negation and temporality, semantic fallback: char n-grams (default) or **HuggingFace `paraphrase-multilingual-MiniLM-L12-v2`** (installed, tested and evaluated) |
| **Quality** | 494 backend + 15 frontend + 64 browser (Playwright) tests · load test · ~96% branch coverage (CI gate 90%) · ruff · mypy · ESLint · CI on every push |
| **Evaluation** | Frozen held-out corpus (25 vignettes × 3 languages): **61/75** inputs agree with author-assigned levels (v1: 32/75; keyword baseline: 17/75); 35/36 reference-urgent inputs flagged P1/P2. See [docs/evaluation.md](docs/evaluation.md) |

> 📖 **Academic report: [docs/REPORT.md](docs/REPORT.md)** · **Full technical guide: [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md)**

> **Not a medical device.** A research prototype; reference levels were assigned by the author, not by clinicians. See [Limitations](#limitations).

---

## Quick start

```bash
make install        # Python venv + npm packages
make run            # builds the React app, serves everything on http://localhost:8000
```

* **Symptom checker** (public): http://localhost:8000
* **Staff dashboard**: http://localhost:8000/staff, sign in as `dr.grigoryan` / `demo1234`
* **API docs** (OpenAPI): http://localhost:8000/docs

Demo accounts (seeded in dev only, refused in prod): `nurse.hakobyan`, `nurse.ivanova`, `dr.grigoryan`, `dr.petrosyan`, `dr.sargsyan`, `admin`. All use the password `demo1234`.

**Try the loop:** open the dashboard in one tab and the symptom checker in another. Click **Request appointment** with the *Possible stroke* example. The booking is stopped, and the CRITICAL alert appears on the dashboard immediately. Acknowledge it, then look at **Audit log** as `admin`.

Deploy: `make deploy` builds and runs it on a Docker + nginx + certbot server over SSH (default: alias `ovh`, https://shtap.doq.am; see `deploy/ovh/deploy.sh`).

Other commands: `make e2e` (browser test of the demo flow, needs Playwright) · `make dev` (hot reload on :5173) · `make check` (everything CI runs) · `make evaluate` · `make compose` (API + PostgreSQL) · CLI: `.venv/bin/python -m scripts.demo "Бабушка упала и не дышит"`

---

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    P[Symptom checker<br/>public] ---|REST| API
    S[Staff dashboard<br/>JWT] ---|REST + SSE| API
  end
  subgraph Server[FastAPI process]
    API[api/<br/>routers · DTOs · auth] --> ORCH[orchestration/<br/>booking · router · alerts · accounts]
    API --> ENG[engine/<br/>triage service · rule inference]
    ORCH --> ENG
    ENG --> NLP[nlp/<br/>normalise · language · extract · negation · temporality]
    NLP --> KB[(knowledge/<br/>SNOMED CT · lexicon · rules<br/>YAML, validated at start-up)]
    ORCH --> PORTS{{domain/ports}}
    PERS[persistence/<br/>SQLAlchemy repositories] -. implements .-> PORTS
    ORCH --> BUS[event bus] --> API
  end
  PERS --> DB[(SQLite / PostgreSQL)]
```

The design is **layered with dependency inversion**. `domain/` is plain dataclasses and repository interfaces with no framework imports. `orchestration/` depends only on those interfaces, and `persistence/` implements them. Only `container.py` (the composition root) knows the concrete classes. Full design, sequence diagrams and data model: **[docs/architecture.md](docs/architecture.md)**. The reasons for each major choice are recorded in **[docs/adr/](docs/adr/)**.

```
app/
  core/           config (fail-fast in prod), security (scrypt, JWT), rate limit, middleware
  domain/         triage · booking · alerts · staff dataclasses, repository ports
  knowledge/      SNOMED CT subset, multilingual lexicon, inference rules (YAML) + validators
  nlp/            normaliser, language ID, tokenizer, extractor, negation, temporality, semantic fallback
  engine/         TriageService (use case), InferenceEngine (scoring + safety floors), messages
  orchestration/  BookingService, PriorityRouter, AlertService (queue, escalation), EventBus, accounts
  persistence/    SQLAlchemy models, repositories (optimistic locking), UTC datetime type
  api/            DTOs, auth dependencies, routers: triage, bookings, alerts, staff, auth, events, knowledge, ops
  container.py    composition root          main.py   app factory, health, SPA serving
frontend/src/     api client + SSE parser · auth context · pages · components · tests
tests/            unit, integration (real SQLite), HTTP contract, cross-lingual corpora
scripts/          evaluate.py (report + baseline), demo.py (CLI)
docs/             architecture, ADRs, evaluation report, defence guide
```

## How a request flows

1. **NLP** (`nlp/`): Unicode/orthographic normalisation → script-based language ID (code-switching flagged); Latin text is also read as **romanized Armenian and Russian** ("glukhs cavum e", "bolit golova") and the reading the lexicon understands best wins → offset-preserving tokens → **phrase and order-free proximity matchers** over morphological stems → **negation** (pre / gap / post scopes, pseudo-negation, three languages) → **temporality** ("last year" ⇒ past history, unless "since"/"still") → typo-tolerant **semantic fallback** with polarity and stopword guards → vitals (°C/°F) and demographics (age, pregnancy, postpartum).
2. **Inference** (`engine/inference.py`): `score = max(finding) + capped burden + Σ rule adds`, then **safety floors**: rules can only raise urgency, so a high-risk pattern (FAST-positive stroke, fever under 3 months, postpartum haemorrhage) is never averaged away. Every point appears in `score_breakdown`, and every rule carries a written clinical rationale.
3. **Routing** (`orchestration/router.py`): an explicit policy table. P1 → intercept + CRITICAL alert; P2 → call-back + HIGH; P3 → same-day slot + notice; uncertain → nurse review (never silently auto-booked).
4. **Alerting** (`orchestration/notifications.py`): a persisted priority queue (CRITICAL first). Responders are chosen by rank and patient language. Unacknowledged alerts escalate nurse → physician → senior. Alerts raised while nobody is on duty are delivered when someone starts a shift. Each change is a version-checked write, so a concurrent acknowledgement can never be overwritten. Every state change is pushed to dashboards over **SSE** and written to the **audit log**.

## API

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/api/v1/triage` | public, rate-limited | Classify one description |
| POST | `/api/v1/bookings` | public, rate-limited | Book → triage → route → book / intercept / hold |
| POST | `/api/v1/auth/login` · GET `/auth/me` | public / token | Staff sign-in (JWT) |
| GET | `/api/v1/alerts[/{id}]` | staff | Alert feed, open and most urgent first |
| POST | `/api/v1/alerts/{id}/acknowledge` | rostered clinician | Acknowledge **as the signed-in user** (stops escalation) |
| GET | `/api/v1/events` | staff | Live updates, `text/event-stream` |
| GET · PATCH | `/api/v1/staff[/{id}]` | staff (self or admin) | Roster and duty status |
| POST | `/api/v1/bookings/track` | public, rate-limited | A request's stage by its reference (no personal details) |
| GET | `/api/v1/bookings[/{id}]` · `/triage/batch` | staff | Booking records · batch QA |
| GET | `/api/v1/audit` | admin | Append-only audit trail |
| GET | `/api/v1/ontology/concepts[/{ref}]` · `/rules` | public | Knowledge base (transparency) |
| GET | `/health` · `/api/v1/stats` | public · staff | Liveness/readiness (DB probe) · counters |

## Evaluation

`make evaluate` regenerates [docs/evaluation.md](docs/evaluation.md). The method:

* The **development corpus** (49 vignettes × 3 languages) was used for tuning, so its 100% only measures fit.
* The **held-out corpus** (25 × 3) was **frozen before any v2 change**, is checksum-guarded by a test, and was never used for tuning.
* The three language versions of a vignette are not independent, so confidence intervals **resample whole vignettes**. The report also shows per-language results, a confusion matrix, what each error does to the booking workflow, a no-fuzzy ablation and a keyword baseline.

| Held-out (25 vignettes × 3) | Agree | 95% CI (vignette bootstrap) | Under | Urgent P1/P2 flagged | κ<sub>w</sub> |
|---|---:|---:|---:|---:|---:|
| **Default engine** | **61/75** | 66.7–94.7% | 11 | 35/36 | 0.87 |
| Ablation: no fuzzy fallback | 61/75 | 66.7–94.7% | 11 | 35/36 | 0.87 |
| Engine + HuggingFace MiniLM | 60/75 | 65.3–93.3% | 10 | 35/36 | 0.85 |
| v1 (before this work) | 32/75 | — | 38 | — | — |
| Keyword baseline | 17/75 | 10.7–36.0% | 53 | 11/36 | 0.15 |

These are agreement rates with labels assigned by the author, not clinical accuracy.

## Configuration

All settings are environment variables. See [.env.example](.env.example). With `TRIAGE_ENV=prod` the app **refuses to start** if the JWT secret is weak, if demo accounts are enabled, or if the database is in-memory.

## Limitations

* **Clinical validity**: reference levels come from the author's MTS/ESI reasoning, and the held-out set was written by the same person. Clinician-labelled data with inter-rater agreement is required before any clinical claim. Software of this kind would likely fall under medical-device regulation; no classification has been assessed.
* **Language coverage**: romanized Armenian and Russian ("glukhs cavum e", "bolit golova") are handled, but measured only on a 62-input development set written by the author (evaluation report §7); unusual spellings can still be missed. Some Russian case forms of age expressions are missed too (see the error analysis in the evaluation report).
* **Scale**: one API process. The event bus, rate limiter and alert queue are in-process. The interfaces are designed so they can be replaced with Redis or PostgreSQL LISTEN/NOTIFY ([ADR-0004](docs/adr/0004-live-updates-sse.md)).
* **SNOMED CT**: a hand-curated subset of 64 concepts. Production use needs a licence and a terminology server (FHIR `$lookup`).
* **Schema migrations** use `create_all`. Alembic would be added before the first production deployment.
