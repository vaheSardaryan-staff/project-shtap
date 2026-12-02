# Multilingual Automated Medical Triage Classifier

A natural-language triage engine that reads symptom descriptions in **Armenian, Russian or English**, maps them to **SNOMED CT** clinical concepts, computes an explainable **5-level clinical priority**, and runs an **automated priority router**. The router intercepts the appointment-booking loop for high-urgency cases and alerts on-duty medical staff through a **priority notification queue with escalation**.

```
"Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս, սառը քրտինք։ Ջերմություն չունեմ։"   (age 58, diabetic)

 P1 IMMEDIATE   score 100.0   (lang hy, 3.5 ms)
  + 29857009   Chest pain (finding)          ← “կուրծքս ուժեղ ցավում” [radiating, severe]
  + 52613005   Excessive sweating (finding)  ← “քրտինք”
  - 386661006  Fever (finding)               negated by “չունեմ”
  Rules: CARDIO_ACS_SUSPECTED +12 · CARDIO_RADIATING_CHEST_PAIN +8 · CARDIO_CHEST_PAIN_COMORBID +6 (floor P2)
  → Booking intercepted · CRITICAL alert → on-duty physician · patient told to call 911 / 103 (in Armenian)
```

| Requirement | Implementation |
|---|---|
| NLP over hy / ru / en symptom text | Script-based language ID, Unicode and orthographic normalisation, offset-preserving tokenizer, **regex-semantic extractor** (phrase + order-free proximity matchers over morphological stems), trilingual **NegEx-style negation**, severity, onset and course modifiers, temperature and demographic extraction |
| Lightweight HuggingFace transformer *or* regex-semantic classifier | Both. The deterministic regex-semantic layer is primary. A **semantic fallback** handles typos and paraphrases using either a dependency-free char-n-gram backend (default) or the HuggingFace `paraphrase-multilingual-MiniLM-L12-v2` sentence-embedding backend (`TRIAGE_SEMANTIC_BACKEND=transformer`) |
| Structured medical taxonomy: SNOMED CT | 58 SNOMED CT findings plus 7 comorbidity concepts with FSNs and hy/ru/en preferred terms. **Every SCTID is validated at start-up** (Verhoeff check digit + partition identifier) |
| Custom rule inference tables over symptom combinations and demographics | `inference_rules.yaml`: concept acuity weights, modifier adjustments, and **50 named rules** (red flags, syndromes such as ACS, stroke, sepsis and meningitis, paediatric, geriatric, obstetric and comorbidity rules) with safety floors and a clinical rationale for each |
| Clinical risk priority output | 5 levels (P1 IMMEDIATE … P5 NON-URGENT), score 0–100, max wait time, pathway flags, localised recommendation, and a **full score breakdown** so every point can be audited |
| Automated priority router that intercepts booking and alerts staff | `PriorityRouter` policy table → `BookingService` (intercept, call-back, nurse review, fast-track or book) → `AlertService` (`asyncio.PriorityQueue`, CRITICAL > HIGH > NORMAL; language-aware responder selection; acknowledgement; **automatic escalation** up the on-call chain when an alert isn't acknowledged) |
| FastAPI backend | Versioned REST API, OpenAPI docs at `/docs`, and a demo console at `/` |
| Comprehensive cross-lingual test suite | **323 tests, 97% line coverage**. The corpus has 31 clinical vignettes × 3 languages, plus **cross-lingual invariance tests** (same vignette, same priority in every language) |

---

## Quick start

```bash
make install          # python3 -m venv .venv && pip install -r requirements-dev.txt
make run              # http://localhost:8000  (demo console)  ·  /docs (Swagger UI)
make test             # 323 tests
make evaluate         # writes docs/evaluation.md
make docker           # containerised run
```

CLI demo without a server:

```bash
.venv/bin/python -m scripts.demo "У отца внезапно перекосило лицо и нарушена речь"
```

Requires Python ≥ 3.9. Runtime dependencies are FastAPI, Uvicorn, Pydantic v2, PyYAML and httpx. **No model download is needed** unless you opt into the transformer backend (`pip install -r requirements-ml.txt`).

---

## Architecture

```mermaid
flowchart LR
    A[Patient text<br/>hy · ru · en] --> N[Normaliser<br/>NFC · case-fold · Armenian marks · ё→е]
    N --> L[Language ID<br/>script statistics · code-switching]
    N --> T[Tokenizer<br/>offsets · clauses]
    T --> X[Regex-semantic extractor<br/>phrase + proximity matchers]
    X --> NEG[Negation<br/>pre / gap / post scopes]
    X --> SEM[Semantic fallback<br/>char-n-gram or HF MiniLM]
    NEG --> V[Vitals & demographics<br/>temperature · age · pregnancy]
    SEM --> V
    V --> M[Modifier attachment<br/>severe · sudden · radiating …]
    M --> F[(SNOMED CT findings)]
    F --> I[Rule inference engine<br/>weights · burden · rules · floors]
    I --> R[TriageResponse<br/>level · score · trace]
    R --> PR{Priority router}
    PR -- P1 --> E[Intercept · CRITICAL alert]
    PR -- P2 --> C[Intercept · HIGH alert · call-back]
    PR -- uncertain --> NR[Hold · nurse review]
    PR -- P3 --> FT[Same-day slot · NORMAL notice]
    PR -- P4/P5 --> B[Standard / routine booking]
    E & C & NR & FT --> Q[[asyncio PriorityQueue]]
    Q --> D[Dispatcher → on-duty staff<br/>log · inbox · webhook]
    D --> W[Escalation watchdog<br/>re-route if not acknowledged]
```

### Repository layout

```
app/
  knowledge/                  ← knowledge-engineering layer (data-driven, validated at load)
    data/snomed_ct_subset.yaml   SNOMED CT concepts: SCTID, FSN, body system, hy/ru/en terms
    data/lexicon.yaml            multilingual stems, matchers, exemplars, modifiers, negation cues
    data/inference_rules.yaml    levels, acuity weights, modifier adjustments, 50 rules
    ontology.py  lexicon.py  rules.py
  nlp/                        ← normalizer, language, tokenizer, negation, extractor, semantic
  engine/                     ← inference engine, triage service, localised messages
  orchestration/              ← priority router, booking loop, alert queue, staff roster
  api/routes.py  main.py  schemas.py  config.py
  static/index.html           ← demo console (triage + live staff-alert feed)
tests/                        ← 323 tests + data/cross_lingual_cases.yaml
scripts/                      ← evaluate.py (report), demo.py (CLI)
docs/evaluation.md            ← generated evaluation report
```

---

## 1. Knowledge-engineering layer

The clinical knowledge lives in **three separated, declarative artefacts**. Clinicians can review and version them without touching Python:

1. **Ontology** (`snomed_ct_subset.yaml`): *what* can be recognised. Each SNOMED CT concept has its SCTID, Fully Specified Name, semantic tag, body system, and preferred terms in all three languages. Start-up fails if any SCTID has an invalid Verhoeff check digit or a wrong partition, or if a key is duplicated or a translation is missing.
2. **Lexicon** (`lexicon.yaml`): *how* each concept is said. It contains:
   - **Morphological stems** per language (`бол\w*` → боль/болит/болями; `ցավ\w*` → ցավ/ցավում/ցավեր), with negative look-aheads for known traps (`голов(?!окруж)` so "головокружение" isn't read as a head, `հազ(?!ար)` so "հազար" (thousand) isn't read as a cough).
   - **Proximity matchers** `{near: [HEAD, PAIN], window: 3}`. Both stems must appear in the same clause, in any order, within N tokens. Russian and Armenian word order is free, so one rule covers "болит голова", "голова болит", "боль в голове", "գլուխս ցավում է" and "ցավում է գլուխս".
   - **Exemplars** for the semantic layer, plus modifier cues, negation cues, demographic and vital-sign patterns.
3. **Inference tables** (`inference_rules.yaml`): *how urgent*. This file holds the acuity weights, modifier adjustments and named rules. Each rule has conditions, effects, a category and a written clinical rationale.

Cross-validation at load time makes these errors fail fast: a rule naming an unknown concept, a condition key or modifier that doesn't exist, a concept without a weight or without matchers in some language, or level thresholds that don't decrease monotonically. These failures are covered by tests.

## 2. NLP pipeline

| Stage | Notes |
|---|---|
| **Normalisation** | NFC; case-folding; removes Armenian in-word marks (`ցավո՞ւմ` → `ցավում`); maps `։` to `.` and `՝` to `,`; `ё` → `е`; strips Russian stress marks; unifies apostrophes |
| **Language ID** | The three languages use three alphabets, so script statistics give near-perfect identification with no model. Code-switched text (common in Armenia) is flagged `mixed`. Every language's matchers run on every text, so a mixed sentence like "Գլուխս ցավում է, и температура 39,6" is fully understood |
| **Extraction** | Phrase and proximity matchers produce *mentions*. A specific phrase suppresses a less specific concept it contains ("нос не дышит" is nasal congestion, not respiratory arrest; "vaginal bleeding" isn't generic bleeding) |
| **Negation** | Three scopes: **pre** ("no fever", "нет температуры", "առանց ջերմության"), **gap**, i.e. inside a proximity match ("голова **не** болит", "գլուխս **չի** ցավում"), and **post**, which matters for SOV Armenian and Russian existential negation ("ջերմություն **չունեմ**", "температуры **нет**"). Scopes stop at punctuation and contrastive words ("but", "но", "բայց"). **Pseudo-negations** are ignored: "doesn't go away", "не проходит", "չի անցնում" and "не могу …" express persistence or inability, not absence |
| **Safety bias** | Coordinating "and / и / և / ու" also ends negation scope. So "no fever and chest pain" reports chest pain as **present**: when the reading is ambiguous, the system chooses over-triage |
| **Modifiers** | severe, mild, sudden, worsening, chronic and radiating attach to the nearest finding. Radiation and sudden onset may sit in their own clause ("chest pain, radiating to the left arm"), so they are scoped to the sentence |
| **Vitals** | Temperature in °C or °F, with comma or dot decimals, and only when there is temperature context. ≥ 38 °C asserts fever even if the text negates it; < 37.5 °C refutes "температура 36,6" |
| **Demographics** | Age ("72 years old", "мне 45 лет", "67-летний", "78 տարեկան", "3 ամսական"), infant or elderly cues, and pregnancy with negation ("հղի չեմ"). Durations ("болит 2 года") and gestational age ("30 շաբաթական հղի") are deliberately **not** read as age. Values in the request always override values inferred from text |
| **Semantic fallback** | Runs only on token windows no lexicon matcher covered. The char-tri-gram TF-IDF cosine has a length-ratio penalty and a **bidirectional token-alignment guard**, so "хочу продлить рецепт" never matches "хочу умереть". Matches are down-weighted (× 0.85) and force **human review** if they drive an urgent level |

## 3. Inference engine (explainable scoring)

```
finding_score = weight(concept) + Σ modifier adjustments        (× 0.85 if semantic-only)
score         = max(finding_score) + min(15, 0.15 × Σ other findings) + Σ rule.add     → clamp 0..100
level         = threshold(score)  →  min(level, Σ rule.floor)
```

* **Demographic and vital-sign rules share a capped budget** (`context_add_cap`, 10 points). Age bands and temperature can't stack a case into P1 on their own; high-risk demographic patterns escalate through floors instead.
* **Safety floors only raise urgency.** A high-risk pattern (FAST-positive stroke, fever in an infant under 3 months, chest pain in an adult ≥ 35) can never be averaged away by other mild findings.
* Rule vocabulary: `all`, `any` + `min_any`, `none`, `any_groups`, `modifiers_all`, `modified_any`, `age_min/max`, `sex`, `pregnant`, `comorbidities_any`, `temperature_min`.
* Rules draw on the Manchester Triage System discriminators, ESI high-risk criteria, NICE NG51 (sepsis), NG143 (fever in under-5s), CG176 (head injury), FAST/BE-FAST and the WAO anaphylaxis criteria. They paraphrase these sources rather than reproduce them.
* Every response includes `score_breakdown` and `fired_rules` with each rule's rationale, so a clinician can see exactly why a level was chosen.

## 4. Automation and orchestration

| Level | Router action | Booking | Staff alert |
|---|---|---|---|
| P1 IMMEDIATE | `EMERGENCY_INTERCEPT` | **blocked**; patient told to call 911 / 103 | **CRITICAL**, routed straight to a physician (rank ≥ 2) |
| P2 EMERGENT | `CLINICIAN_CALLBACK` | **paused**; call-back within 10 min | **HIGH** |
| P3 URGENT | `FAST_TRACK` | same-day urgent slot | NORMAL (heads-up) |
| P4 STANDARD | `STANDARD_BOOKING` | standard slot | — |
| P5 NON-URGENT | `ROUTINE_BOOKING` | routine or telemedicine | — |
| Uncertain (no symptoms recognised, low confidence, fuzzy-driven) | `NURSE_REVIEW` | **held** | NORMAL |

Pathway flags `MENTAL_HEALTH_CRISIS`, `STROKE_PATHWAY` and `SEPSIS_SCREEN` always raise the alert to at least HIGH.

**Alert lifecycle:** `QUEUED → DISPATCHED → (ESCALATED)* → ACKNOWLEDGED`

* An `asyncio.PriorityQueue` orders alerts by (priority, FIFO sequence), so a resuscitation alert can never wait behind routine traffic.
* The dispatcher picks the responder by escalation rank, preferring staff who speak the patient's language. It then fans the alert out to the channels: structured log, in-app inbox, and an optional **webhook** (`TRIAGE_ALERT_WEBHOOK_URL`) for a pager, SMS or Telegram integration.
* A watchdog escalates any alert that isn't acknowledged before its deadline to the next rank: nurse → physician → senior on-call. Deadlines are configurable; CRITICAL defaults to 60 s.
* Each alert summary carries the SNOMED codes, age, language and fired rules, so the clinician has the context before calling back.

## 5. API

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/triage` | Classify one description |
| POST | `/api/v1/triage/batch` | Classify up to 100 descriptions (QA / evaluation) |
| POST | `/api/v1/bookings` | Booking request → triage → route → book, intercept or hold |
| GET | `/api/v1/bookings/{id}` | Booking status |
| GET | `/api/v1/alerts?status=` | Staff alert feed, most urgent first |
| POST | `/api/v1/alerts/{id}/acknowledge` | Acknowledge (stops escalation) |
| GET / PATCH | `/api/v1/staff`, `/api/v1/staff/{id}` | On-duty roster |
| GET | `/api/v1/ontology/concepts[/{sctid or key}]` | SNOMED CT concepts, matchers, referencing rules |
| GET | `/api/v1/rules` | Full inference tables (transparency) |
| GET | `/health`, `/api/v1/stats` | Ops |

```bash
curl -s localhost:8000/api/v1/bookings -H 'content-type: application/json' -d '{
  "patient_id": "P-1001",
  "text": "Իմ 2 ամսական երեխան ունի 38.5 ջերմություն",
  "contact_phone": "+374 00 000000"
}' | jq '{status, routing, alert_id, level: .triage.priority.code}'
```
```json
{ "status": "INTERCEPTED_CALLBACK",
  "routing": { "action": "CLINICIAN_CALLBACK", "intercepted": true, "alert_priority": "HIGH",
               "reason": "Triage level 2 (EMERGENT)" },
  "alert_id": "ALR-…", "level": "EMERGENT" }
```

## 6. Testing and evaluation

```
tests/test_knowledge_base.py   SCTID validation, ontology↔lexicon↔rules integrity, fail-fast on broken data
tests/test_nlp.py              normalisation, language ID, negation (hy/ru/en, pseudo-negation, scope), proximity,
                               modifiers, temperature (°C/°F), age/pregnancy inference and its traps
tests/test_inference.py        scoring, burden cap, safety floors, demographic/comorbidity/temperature rules, E2E
tests/test_cross_lingual.py    31 vignettes × 3 languages, cross-lingual invariance + SNOMED-code agreement,
                               no false positives on administrative messages
tests/test_orchestration.py    routing policy, roster, queue ordering, dispatch, ack, escalation, interception
tests/test_api.py              HTTP contract, validation (422), full booking → alert → ack flow
```

`make evaluate` produces [`docs/evaluation.md`](docs/evaluation.md):

| Language | Cases | Level accuracy | Under-triage | Concept recall |
|---|---:|---:|---:|---:|
| hy | 31 | 100% | 0 | 100% |
| ru | 31 | 100% | 0 | 100% |
| en | 31 | 100% | 0 | 100% |

Cross-lingual invariance is 31/31, with 0 false positives on administrative messages. Median latency is about 1.5 ms per assessment on a laptop CPU.

> **Honest caveat.** The lexicon and weights were calibrated while this corpus was being built, so these are *development-set* results, not a held-out clinical validation. A real deployment would need an independent, clinician-labelled corpus and a prospective study.

## 7. Configuration

| Variable | Default | Meaning |
|---|---|---|
| `TRIAGE_SEMANTIC_BACKEND` | `charngram` | `charngram` / `transformer` / `none` |
| `TRIAGE_SEMANTIC_THRESHOLD` | 0.60 (charngram), 0.80 (transformer) | similarity cut-off |
| `TRIAGE_EMERGENCY_NUMBER` | `911 / 103` | number shown to patients (Armenia: 911 unified, 103 ambulance) |
| `TRIAGE_REVIEW_CONFIDENCE` | 0.75 | below this, the case goes to nurse review |
| `TRIAGE_ACK_TIMEOUT_CRITICAL/HIGH/NORMAL` | 60 / 300 / 1800 s | escalation deadlines |
| `TRIAGE_ALERT_WEBHOOK_URL` | — | POST alerts to an external pager or messenger |

## 8. Design principles

* **Safety first.** Floors only raise urgency. Ambiguity resolves towards over-triage. Uncertain or unrecognised input is never auto-booked.
* **Explainability.** Every decision traces back to findings, modifiers and named rules with written rationales.
* **Privacy.** Logs contain assessment IDs, SNOMED codes and levels, never the raw symptom text.
* **Separation of knowledge and code.** Clinicians edit YAML, engineers edit Python, and start-up validation joins the two.
* **Determinism.** The default pipeline is pure Python and reproducible. The ML component is optional and only acts as a fallback.

## 9. Limitations and roadmap

* This is a **decision-support prototype, not a certified medical device** (it would be EU MDR class IIa / FDA SaMD). Outputs must be reviewed by qualified staff.
* The SNOMED CT subset is curated by hand. Production use requires a SNOMED International / NRC licence and validation against a terminology server (FHIR `CodeSystem/$lookup`).
* Armenian and Russian written in **Latin transliteration** ("glukhs cavuma", "bolit golova") isn't handled yet. The planned fix is a transliteration normaliser before matching.
* Hedging ("maybe a fever") is treated as present, which is conservative. Temporality (a past vs. current symptom) isn't modelled.
* State is held in memory inside `BookingService`, `AlertService` and `StaffRoster`. Each is a small, self-contained class, so swapping in PostgreSQL (bookings and audit trail), Redis Streams (the alert queue) or an HR rota system means changing a single class.
