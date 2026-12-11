# Shtap: Multilingual Clinical Triage

> *Shtap* (Armenian **շտապ**, "urgent", as in *շտապ օգնություն*, ambulance) reads symptoms in Armenian, Russian and English, and pulls urgent ones out of the booking queue.

**Authors:** Vahe Sardaryan and Ani Hayrapetyan · Project S5, Université Française en Arménie (UFAR), 2026 · Supervisor: Varazdat Avetisyan, PhD

**Live demo: [shtap.doq.am](https://shtap.doq.am)** · staff sign-in `dr.grigoryan` / `demo1234`

A clinical decision-support system that reads free-text symptom descriptions in **Armenian, Russian or English** (also Armenian and Russian typed in Latin letters), maps them to **SNOMED CT** concepts, assigns an explainable **5-level priority**, and runs an **automated priority router**: urgent appointment requests are intercepted and on-duty staff are alerted in real time, with escalation up the on-call chain.

```
"Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս, սառը քրտինք։ Ջերմություն չունեմ։"   (age 58, diabetic)

 P1 IMMEDIATE   score 100   (lang hy, ~3 ms)
  + 29857009   Chest pain (finding)          ← “կուրծքս ուժեղ ցավում” [radiating, severe]
  + 52613005   Excessive sweating (finding)  ← “քրտինք”
  - 386661006  Fever (finding)               negated by “չունեմ”
  Rules: CARDIO_ACS_SUSPECTED · CARDIO_RADIATING_CHEST_PAIN · CARDIO_CHEST_PAIN_ADULT · CARDIO_CHEST_PAIN_COMORBID
  → Booking intercepted · CRITICAL alert → on-duty physician (live on the dashboard)
```

<p>
  <img src="docs/screenshots/landing.png" alt="Landing page: the symptom form" width="49%">
  <img src="docs/screenshots/symptom-checker.png" alt="Result for an Armenian description, with the understood words highlighted" width="49%">
  <img src="docs/screenshots/staff-dashboard.png" alt="Staff alert queue with priority lanes and the on-call chain" width="49%">
  <img src="docs/screenshots/request-status.png" alt="Check my request: the stages of a request by its reference" width="49%">
</p>

| | |
|---|---|
| **Backend** | Python 3.13 · FastAPI · SQLAlchemy 2 (async) · SQLite / PostgreSQL · JWT auth · Server-Sent Events |
| **Frontend** | React 19 · TypeScript (strict) · Vite · **Material Plus** (Material Design 3 components on Base UI; theme generated from the logo colour) · Tabler icons · Vitest + Testing Library · Playwright E2E |
| **Knowledge** | **SNOMED CT** subset (67 concepts) verified against the International Edition through a FHIR terminology server, with its **IS-A hierarchy**; 72 inference rules, which can be written as SNOMED CT subsumption constraints (`<< 131148009 \|Bleeding\|`) |
| **NLP** | Deterministic regex-semantic extractor, trilingual negation and temporality, semantic fallback with a threshold **tuned on development data** ([docs/tuning.md](docs/tuning.md)): char n-grams (default) or **HuggingFace `paraphrase-multilingual-MiniLM-L12-v2`** as an int8 ONNX model (118 MB, no PyTorch; one build flag puts it in the Docker image) |
| **Quality** | 970 backend + 33 frontend + 96 browser (Playwright, incl. axe WCAG 2 A/AA scans: no serious or critical issues) tests · load test · ~96% branch coverage (CI gate 90%) · ruff · mypy · ESLint · CI on every pull request |
| **Evaluation** | Frozen held-out corpus (25 vignettes × 3 languages): **61/75** inputs agree with author-assigned levels in the blind run (v1: 32/75; keyword baseline: 17/75); 63/75 after fixing two errors that run found (no longer blind). See [docs/evaluation.md](docs/evaluation.md). **External benchmark** on 45 published, physician-labelled vignettes: 59% correct in the blind run, vs 53% for 22 symptom checker apps and 61% for 91 laypeople; emergencies were its weak spot. After fixing what it found: 76%, 80% of emergencies (not blind) ([docs/external-benchmark.md](docs/external-benchmark.md)). **Against plain ChatGPT** on the same cases: ChatGPT is more accurate on the physicians' cases (81% vs 76%, emergencies 93% vs 80%), but asked twice it changed 18 of 210 answers, 6 of them across the urgent line, and its level sometimes depended on the language; Shtap changed none ([docs/llm-comparison.md](docs/llm-comparison.md)) |
| **Hosting** | **OVH** VPS (Docker container behind nginx, Let's Encrypt HTTPS) · DNS on **Cloudflare** · one-command deploy (`make deploy`); live at https://shtap.doq.am |

> 📖 **Academic report: [docs/REPORT.md](docs/REPORT.md)** · **Full technical guide: [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md)**

> **Not a medical device.** A research prototype; reference levels were assigned by the authors, not by clinicians. See [Limitations](#limitations).

## Requirements coverage

The project brief (topic 11, *Multilingual Automated Medical Triage Classifier*), point by point:

| The brief asks for | Where it is | How to check |
|---|---|---|
| NLP that evaluates symptoms written in **Armenian, Russian or English** | `app/nlp/`: language detection, regex-semantic extractor, trilingual negation and temporality, and a reader for Armenian and Russian typed in Latin letters | `tests/test_cross_lingual.py` (430 tests); in the held-out run every vignette got the same priority in all three languages (25/25) |
| …matched to a **structured medical taxonomy** | every finding is a SNOMED CT concept with its code (`app/knowledge/data/snomed_ct_subset.yaml`) | each result lists the SCTIDs; *How this was decided* → SNOMED CT codes |
| …with **clinical risk priorities** as output | five levels, P1–P5 (informed by MTS and ESI), with the score breakdown and every rule that fired | held-out: 61/75 blind agreement with the authors' labels, κ<sub>w</sub> 0.87 ([evaluation](docs/evaluation.md)); 45 published physician-labelled vignettes: 59% blind ([external benchmark](docs/external-benchmark.md)) |
| Knowledge layer **built on the SNOMED CT ontology** | 67 concepts checked against the 2026-07-01 International Edition through a FHIR terminology server (`scripts/snomed_sync.py`); their IS-A hierarchy (237 ancestor concepts) is stored and used for subsumption in the rules. The app refuses to start if a code's name differs from the release | `python -m scripts.snomed_sync --check`; `tests/test_knowledge_base.py::TestSnomedHierarchy`; the *Is a* column on the Knowledge page |
| **Rule inference tables** scoring **symptom combinations** and **demographic variables** | `app/knowledge/data/inference_rules.yaml`: 72 rules, of which 36 cover symptom combinations (some read risk context such as a recent operation or malaria travel), 21 demographics (age bands, pregnancy, recent birth, chronic conditions), 13 red flags and 2 vital signs | `tests/test_inference.py`; the Rules tab of the Knowledge page |
| A **priority router** that **intercepts the booking loop** for high-urgency classifications | `app/orchestration/router.py` + `booking.py`: P1 booking stopped ("call an ambulance"), P2 paused for a call-back, unclear text held for a nurse | `tests/test_orchestration.py`; the booking demo on the live site |
| …and **alerts on-duty staff** through **high-priority notification queues** | `app/orchestration/notifications.py`: a priority queue, the on-duty roster, escalation nurse → physician → senior on-call, acknowledgement deadlines, a live dashboard (SSE) and an optional webhook | `tests/test_orchestration.py`; `scripts/load_test.py` (100 urgent bookings reach all 10 open dashboards) |
| A **FastAPI** backend | `app/main.py`, `app/api/` | OpenAPI docs at `/docs` |
| **Lightweight HuggingFace transformers**… | `paraphrase-multilingual-MiniLM-L12-v2` as an int8 ONNX model (118 MB, ONNX Runtime, no PyTorch), a selectable backend for the semantic layer. `docker build --build-arg SEMANTIC_BACKEND=transformer` puts the model in the image; CI builds that image and checks it offline | `tests/test_transformer.py`; evaluation §1, §5, §6 |
| …**or fine-tuned regex-semantic classifiers** | the default engine: regex lexicon plus a character-trigram semantic fallback whose threshold `scripts/tune.py` chooses on development data only | [docs/tuning.md](docs/tuning.md); `tests/test_tuning.py` fails if the default leaves the tuned range |
| A **comprehensive test suite of cross-lingual symptom queries** | 970 backend tests. The cross-lingual ones require the same priority and the same SNOMED CT codes in every language. Also 33 frontend and 96 browser tests | `make check-all` |

Production runs the regex-semantic engine with the char-trigram fallback. On the development probes MiniLM recovered 4 of 34 misspellings and paraphrases at its tuned threshold, against 19 of 34 for char trigrams; only one of its four ("tooth ake") was one the trigrams missed ([docs/tuning.md](docs/tuning.md)). The HuggingFace backend stays one flag away.

---

## What it does

**For patients** (public, no sign-up; the page follows the browser language, and the result answers in the language the symptoms were written in)

* **Describe the symptoms in your own words**, in any of the three languages, in any alphabet.
* **Check urgency**: the result opens in a dialog with one of five levels, what to do now, and **your own message with the understood words highlighted** (negated ones struck through). *How this was decided* shows every rule and point. Nothing is booked at this step.
* **Request appointment** from the result, with a name and phone number. Urgent requests are not booked: at P1 the patient is told to call an ambulance and the doctor on duty is alerted; at P2 the booking is paused and staff are alerted to call back; unclear text is held for a nurse's review.
* Every request gets a **reference number** (`BKG-…`). **Check my request** in the header shows where it is: received → sent to the clinic team → (moved up) → picked up by a clinician. It shows the stage only, never names, phone numbers or symptoms.

**For clinic staff** (sign-in)

* **Alert queue**, updated live: waiting alerts in **priority lanes** (Critical → High → Normal), **numbered in the order to handle them** (most urgent first, oldest first within a lane). Each card shows the patient, a tap-to-call phone number, what to do, their own words and the findings; codes and history are under *Details*. **I'm handling this** (with an optional note) acknowledges the alert.
* **Who gets alerts**: the on-call chain. An alert goes to someone on shift at step 1 (nurses); if nobody acknowledges in time (Critical 1 min, High 5 min, Normal 30 min) it moves to step 2 (physicians), then step 3 (senior on-call). Critical alerts start with the physicians. At the top of the chain the alert is re-sent up to three times and then stays overdue at the top of the queue. With nobody on shift, alerts wait as *Unassigned* and go out as soon as someone starts a shift. Each clinician switches their own shift on and off.
* **Audit log** (admin): every sign-in, booking, alert, escalation, acknowledgement and shift change. **Knowledge base** (public): the SNOMED CT concepts and rules behind every score.

## Quick start

```bash
make install        # Python venv + npm packages
make run            # builds the React app, serves everything on http://localhost:8000
```

* **Symptom checker** (public): http://localhost:8000
* **Staff dashboard**: http://localhost:8000/staff, sign in as `dr.grigoryan` / `demo1234`
* **API docs** (OpenAPI): http://localhost:8000/docs

Demo accounts (seeded in dev only, refused in prod): `nurse.hakobyan`, `nurse.ivanova`, `dr.grigoryan`, `dr.petrosyan`, `dr.sargsyan`, `admin`. All use the password `demo1234`. The public demo at https://shtap.doq.am runs with these accounts on purpose.

**Try the loop** (locally or on the live demo):

1. Open the dashboard in one tab (as `dr.grigoryan`) and the symptom checker in another.
2. Pick the *Possible stroke* example and press **Check urgency**. The example is in Russian, so the result answers in Russian: press **Записаться на приём** (Request appointment), enter any name and phone number, then **Отправить заявку** (Send request).
3. The booking is stopped, and the CRITICAL alert appears in the queue at once. Note the reference number the patient got.
4. Press **Check my request** in the patient tab: the request is *with the clinic team*. Press **I'm handling this** on the dashboard, then **Refresh**: *a clinician has picked up your request*.
5. Sign in as `admin` and open **Audit log** to see the whole trail.

Other commands: `make e2e` (96 browser tests, needs Playwright) · `make dev` (hot reload on :5173) · `make check` (lint, types, unit tests: CI's backend and frontend jobs) · `make check-all` (adds the browser and load tests) · `make evaluate` · `make tune` (semantic thresholds) · `make snomed-check` (subset vs the SNOMED CT release) · `make docker-hf` (image with the HuggingFace model) · `make compose` (API + PostgreSQL) · CLI: `.venv/bin/python -m scripts.demo "Бабушка упала и не дышит"`

## Deployment

The live demo, **https://shtap.doq.am**, is hosted on an **OVH VPS**: Shtap runs in its own Docker container, published only on localhost, behind nginx with a Let's Encrypt certificate. The domain's DNS is on **Cloudflare**: an A record pointing at the OVH server, set to *DNS only* (not proxied), so HTTPS ends at nginx on the server.

```bash
make deploy        # = deploy/ovh/deploy.sh
```

Builds and runs Shtap on any server with Docker, nginx and certbot, over SSH. Defaults: SSH alias `ovh`, domain `shtap.doq.am`, local port 8100; change them with `SHTAP_HOST`, `SHTAP_DOMAIN` and `SHTAP_PORT`. The script:

1. uploads the source (never `.git`, `.env*`, databases or build output),
2. builds the image on the server and replaces the `shtap` container; the data stays in the `shtap-data` volume,
3. generates the token-signing secret on the server the first time (it never leaves the server),
4. installs an nginx site and a Let's Encrypt certificate of its own if they are missing, and nothing else on the server is touched,
5. checks `/health` over HTTPS.

It is safe to re-run. Point the domain's DNS record at the server before the first run (for shtap.doq.am: the Cloudflare A record above), because certbot checks it. `make docker` and `make compose` (API + PostgreSQL) run the same image locally.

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
frontend/src/     api client + SSE parser · auth · pages (landing + checker, alert queue, audit, knowledge)
                  components (result, highlights, request tracker, alert card, on-call chain) · i18n (hy/ru/en) · tests
tests/            unit, integration (real SQLite), HTTP contract, cross-lingual and romanized corpora, e2e/ (Playwright)
scripts/          evaluate.py (report + baseline), load_test.py, demo.py (CLI), e2e_demo.py (browser walk-through)
deploy/ovh/       one-command deploy: deploy.sh, nginx site template
docs/             academic report, technical guide, architecture, ADRs, evaluation report, defence guide, screenshots
LICENSE           MIT (code); SNOMED CT content excluded
```

## How a request flows

1. **NLP** (`nlp/`): Unicode/orthographic normalisation → script-based language ID (code-switching flagged); Latin text is also read as **romanized Armenian and Russian** ("glukhs cavum e", "bolit golova") and the reading the lexicon understands best wins → offset-preserving tokens → **phrase and order-free proximity matchers** over morphological stems → **negation** (pre / gap / post scopes, pseudo-negation, three languages) → **temporality** ("last year" ⇒ past history, unless "since"/"still") → typo-tolerant **semantic fallback** with polarity and stopword guards → vitals (°C/°F) and demographics (age, pregnancy, postpartum).
2. **Inference** (`engine/inference.py`): `score = max(finding) + capped burden + Σ rule adds`, then **safety floors**: rules can only raise urgency, so a high-risk pattern (FAST-positive stroke, fever under 3 months, postpartum haemorrhage) is never averaged away. Every point appears in `score_breakdown`, and every rule carries a written clinical rationale.
3. **Routing** (`orchestration/router.py`): an explicit policy table. P1 → intercept + CRITICAL alert; P2 → call-back + HIGH; P3 → same-day slot + notice; uncertain → nurse review (never silently auto-booked).
4. **Alerting** (`orchestration/notifications.py`): a persisted priority queue (CRITICAL first). Responders are chosen by rank and patient language. Unacknowledged alerts escalate nurse → physician → senior; at the top of the chain the last responder is reminded up to three times, then the alert stays overdue instead of being re-sent forever. Alerts raised while nobody is on duty are delivered when someone starts a shift. Each change is a version-checked write, so a concurrent acknowledgement can never be overwritten. Every state change is pushed to dashboards over **SSE** and written to the **audit log**.
5. **Follow-up** (`BookingService.progress`): the patient's reference shows the request's stages, read from the alert's history. It returns the stage and the clinician's role only, so a leaked reference reveals nothing personal.

## API

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/api/v1/triage` | public, rate-limited | Classify one description |
| POST | `/api/v1/bookings` | public, rate-limited | Book → triage → route → book / intercept / hold |
| POST | `/api/v1/bookings/track` | public, rate-limited | A request's stages by its reference (`{"reference": "BKG-…"}`); no personal details |
| POST | `/api/v1/auth/login` · GET `/auth/me` | public, rate-limited / token | Staff sign-in (JWT) |
| GET | `/api/v1/alerts[/{id}]` | staff | Alert feed, open and most urgent first |
| POST | `/api/v1/alerts/{id}/acknowledge` | rostered clinician | Acknowledge **as the signed-in user** (stops escalation) |
| GET | `/api/v1/events` | staff | Live updates, `text/event-stream` |
| GET · PATCH | `/api/v1/staff[/{id}]` | staff (self or admin) | Roster and duty status |
| GET | `/api/v1/bookings[/{id}]` | staff | Booking records |
| POST | `/api/v1/triage/batch` | staff | Batch QA (up to 100 descriptions) |
| GET | `/api/v1/audit` | admin | Append-only audit trail |
| GET | `/api/v1/ontology/concepts[/{ref}]` · `/rules` | public | Knowledge base (transparency) |
| GET | `/health` · `/api/v1/stats` | public · staff | Liveness/readiness (DB probe) · counters |

## Evaluation

`make evaluate` regenerates [docs/evaluation.md](docs/evaluation.md). The method:

* The **development corpus** (70 vignettes × 3 languages) was used for tuning, so its 100% only measures fit. The semantic thresholds are tuned on development data only ([docs/tuning.md](docs/tuning.md)).
* The **held-out corpus** (25 × 3) was **frozen before any v2 change** and is checksum-guarded by a test. Its sentences were never used for tuning, but v1 was scored on it and the phenomena behind v1's failures shaped the development corpus, so the v1 → v2 gain is optimistic ([report](docs/REPORT.md) §5.1, §8).
* **Blind vs current.** The blind v2 run (commit `07d3fe2`) agreed on 61/75. Two of its errors were real gaps: a Russian possessive infant age and English "isn't drinking". Lexicon 2.2.0 fixed them, with new development sentences as tests. Held-out runs after that fix are no longer blind for those vignettes, so the blind figure is the one to quote.
* The three language versions of a vignette are not independent, so confidence intervals **resample whole vignettes**. The report also shows per-language results, a confusion matrix, what each error does to the booking workflow, a no-fuzzy ablation and a keyword baseline.

| Held-out (25 vignettes × 3) | Agree | 95% CI (vignette bootstrap) | Under | Urgent P1/P2 flagged | κ<sub>w</sub> |
|---|---:|---:|---:|---:|---:|
| **Default engine, blind run** (commit `07d3fe2`) | **61/75** | 66.7–94.7% | 11 | 35/36 | 0.87 |
| Default engine, current (after the 2 disclosed fixes; not blind) | 63/75 | 68.0–96.0% | 9 | 36/36 | 0.90 |
| Ablation: no fuzzy fallback, current | 63/75 | 68.0–96.0% | 9 | 36/36 | 0.90 |
| Engine + HuggingFace MiniLM (int8 ONNX), current | 62/75 | 68.0–96.0% | 9 | 36/36 | 0.88 |
| v1 (before this work) | 32/75 | — | 38 | — | — |
| Keyword baseline | 17/75 | 10.7–36.0% | 53 | 11/36 | 0.15 |

These are agreement rates with labels assigned by the authors, not clinical accuracy. Of the 9 inputs still rated lower than the reference, all fall under the disputed labels discussed in the report: a self-reported heart attack (ESI level 2, 3 inputs) and a week or two of back or knee pain (P4 vs P5, 6 inputs).

### External benchmark: 45 published vignettes

The held-out set is small and written by us, so `make benchmark` also runs Shtap on the **45 vignettes that researchers have used since 2015 to audit symptom checkers** (Semigran et al., BMJ 2015). Physicians wrote and labelled them: 15 need emergency care, 15 a doctor, 15 self-care. English is the published lay wording, verbatim; Russian and Armenian were machine-translated by a model instance with no access to our code, and are not yet reviewed by native speakers. The protocol (inputs, the mapping P1–P2 → emergency, P3–P4 → doctor, P5 → self-care, metrics) was frozen with the file before the single run. The comparators are public datasets on the same vignettes. `make external-check` re-downloads every source and checks the file against it.

| Same 45 vignettes | Overall | Emergency cases recognised | Non-emergency | Self-care |
|---|---:|---:|---:|---:|
| **Shtap, 3 languages** (135 inputs) | **59%** (CI 47–72%) | **53%** | 82% | 42% |
| Shtap, English only (45) | 60% | 47% | 87% | 47% |
| 22 symptom checker apps, 2020 (796 evaluations) | 53% | 57% | 67% | 35% |
| 91 laypeople (4,095 evaluations) | 61% | 67% | 68% | 47% |

Shtap is in the range of commercial apps and laypeople overall and best on non-emergency cases, but it **recognises fewer emergencies than laypeople**: 8 of 45 emergency inputs got an ordinary appointment with no alert (a swollen leg after a hospital stay, fever after travel to a malaria area, an older man's cough with fever). Warning signs that depended on context were not modelled.

**After the run** we fixed what it exposed (report §6.11): three SNOMED CT concepts (leg pain, erythema, trismus), risk context read from anywhere in the message (a recent hospital stay or operation, malaria travel), eight rules, negated lists («Боли в животе и температуры нет», «Փորացավ կամ ջերմություն չունի»), a "history of" cue that reached too far, «нос не дышит», and four false matches. Each fix was tested on new development sentences, never on the benchmark's. Re-run on the same vignettes, the current code scores **76%** and recognises **80% of emergencies**, books none of them without an alert, and gives the same level in all three languages for 45/45. That is **not blind**: the fixes were chosen after seeing the failures. The blind 59% stays the figure to quote ([frozen copy](docs/external-benchmark-blind.md)). The held-out result did not change (63/75).

**Romanized input:** all 62 development inputs (31 vignettes typed in Latin letters, Armenian and Russian) are read in the right language and get the same priority as their native-script originals, and all 74 English inputs still read as English. These vignettes were written while building the reader, so this measures fit, not generalisation (evaluation report §7).

**Adversarial review:** before the defence we ran 53 inputs meant to break it. 16 came back too low, including "gunshot wound to the chest" (P4) and "I took a whole bottle of pills" (P5). Lexicon 2.1 / rules r3 fix 12; the other 4 follow deliberate rules (e.g. a self-reported heart attack is P2, as in ESI). The fixed cases and harmless look-alikes are a regression set, `tests/data/adversarial_cases.yaml` (14 vignettes × 3 languages, 42/42), and the held-out result is unchanged ([report](docs/REPORT.md) §6.8).

## Configuration

All settings are environment variables. See [.env.example](.env.example). With `TRIAGE_ENV=prod` the app **refuses to start** if the JWT secret is weak, if demo accounts are enabled, or if the database is in-memory.

## Limitations

* **Clinical validity**: reference levels for the development and held-out sets come from the authors' MTS/ESI reasoning, and the held-out set was written by the same people. The external benchmark uses physicians' labels, but on 45 written vignettes; its blind run showed Shtap missing emergencies that depend on context. Those gaps are fixed, but the improvement is measured on the same vignettes, so a fresh external set is needed to confirm it. Clinician-labelled real messages with inter-rater agreement are required before any clinical claim. Software of this kind would likely fall under medical-device regulation; no classification has been assessed.
* **Language coverage**: romanized Armenian and Russian ("glukhs cavum e", "bolit golova") are handled, but measured only on a 62-input development set written by the authors (evaluation report §7); unusual spellings can still be missed. The evaluation's two real phrasing gaps (a Russian possessive infant age, English "isn't drinking") are fixed, but other phrasings will exist.
* **Follow-up**: Shtap records that a clinician picked a request up, not whether the patient was reached or seen; the patient's status page says so. The acknowledgement time limits are demo defaults, not clinically validated.
* **Scale**: one API process. The event bus, rate limiter and alert queue are in-process. The interfaces are designed so they can be replaced with Redis or PostgreSQL LISTEN/NOTIFY ([ADR-0004](docs/adr/0004-live-updates-sse.md)).
* **SNOMED CT**: a subset of 67 concepts, checked against the 2026-07-01 International Edition with their IS-A hierarchy (`scripts/snomed_sync.py`, via a public FHIR terminology server). It is not the full terminology. Production use needs a SNOMED CT licence, and ideally the app would query a licensed terminology server at run time.
* **Schema migrations** use `create_all`. Alembic would be added before the first production deployment.

## Licence

The code is released under the [MIT licence](LICENSE), © 2026 Vahe Sardaryan and Ani Hayrapetyan.

`app/knowledge/data/snomed_ct_subset.yaml` and `snomed_ct_hierarchy.yaml` contain a small set of SNOMED CT® concept identifiers, descriptions and IS-A relationships. SNOMED CT® is a registered trademark of SNOMED International. That content is not covered by the MIT licence: its use is governed by the SNOMED CT Affiliate Licence Agreement, and any use beyond this academic prototype needs a SNOMED CT licence.
