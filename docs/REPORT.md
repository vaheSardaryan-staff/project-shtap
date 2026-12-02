# Shtap: Multilingual Triage that Changes What Happens to a Booking

**How well does Shtap preserve triage priority across Armenian, Russian and English, and where do its errors affect booking decisions?**

*Course project report. The full technical guide is [HOW_IT_WORKS.md](HOW_IT_WORKS.md) (appendices); generated results are in [evaluation.md](evaluation.md).*

---

## Abstract

Shtap reads short symptom descriptions written in Armenian, Russian or English. It maps them to SNOMED CT concepts, assigns an explainable priority from P1 (immediate) to P5 (non-urgent), and uses that priority to change the booking workflow: urgent requests are intercepted and on-duty staff are alerted through a priority queue with escalation.

We evaluated it on a held-out set of 25 clinical vignettes, each written in all three languages (75 inputs), frozen before development of the version reported here. The prototype's priority **agreed with author-assigned reference levels on 61/75 inputs** (95% CI 66.7–94.7%, resampling whole vignettes). 23/25 vignettes received the same priority in all three languages, and 19/25 were classified correctly in all three. Of 36 inputs the reference marks as urgent (P1/P2), 35 were flagged P1/P2. In workflow terms, 3 of these were P1 cases routed as P2: the booking was still intercepted, but with a HIGH rather than a CRITICAL alert. One input (a Russian phrasing of an infant's age) was not intercepted. Overall, 58/75 requests received exactly the booking action their reference level implies. Four others were held for nurse review because no current symptom was recognised.

These figures measure agreement with labels assigned by the author on written vignettes. They are not a clinical validation.

---

## 1. Problem and question

Clinic booking systems let patients self-schedule. A patient describing stroke symptoms should not be offered a slot next Tuesday. In Armenia, patients write in Armenian, Russian or English, often mixing them. The system therefore has to:

1. understand symptoms in three languages with different scripts and rich morphology;
2. produce a priority that a clinician can check;
3. act on that priority, intercepting the booking and alerting staff, reliably.

The question this report answers is:

> **How well does Shtap preserve triage priority across Armenian, Russian and English, and where do its errors affect booking decisions?**

"Preserve across languages" means two things: the same vignette should receive the same priority whatever its language, and that priority should match the reference. "Affect booking decisions" means we count each error by its consequence in the workflow, not only by whether the level is wrong.

---

## 2. System in brief

```mermaid
flowchart LR
  T["Patient text<br/>hy · ru · en"] --> N["NLP<br/>normalise · language ID ·<br/>lexicon matchers · negation · temporality"]
  N --> F["SNOMED CT findings<br/>+ modifiers, age, pregnancy"]
  F --> I["Rule inference<br/>weights + 62 rules + safety floors"]
  I --> P["Priority P1–P5 + score breakdown<br/>+ review flag if uncertain"]
  P --> R{"Router"}
  R -- "P1" --> A["Intercept<br/>+ CRITICAL alert"]
  R -- "P2" --> B["Intercept<br/>+ HIGH call-back"]
  R -- "P3–P5 with review flag<br/>(nothing recognised, low confidence,<br/>urgent result from a fuzzy match)" --> H["Hold for nurse review<br/>+ NORMAL alert"]
  R -- "P3" --> C["Same-day slot<br/>+ NORMAL staff notice"]
  R -- "P4 / P5" --> D["Standard / routine slot"]
  A & B & H & C --> Q[["Priority queue → on-duty clinician<br/>escalates if not acknowledged"]]
```

* **Language understanding** is a deterministic, rule-based pipeline: morphological stems combined by phrase and order-free proximity matchers, NegEx-style negation adapted to three languages, past-history detection, and a fuzzy fallback for typos. An optional HuggingFace sentence-embedding fallback (`paraphrase-multilingual-MiniLM-L12-v2`) is implemented and compared in §5.5.
* **Knowledge** lives in three versioned YAML files: a 64-concept SNOMED CT subset (codes validated by check digit), a trilingual lexicon, and 62 rules, each with a written rationale. The scoring scheme, thresholds and routing are **this project's design**, informed by the Manchester Triage System and ESI but not taken from them. They are not clinically validated.
* **Uncertain input is never auto-booked.** If no symptom is recognised, extraction confidence is low, or an urgent result depends on a fuzzy match, a P3–P5 request is **held for a nurse** instead of receiving a slot. P1/P2 requests are intercepted regardless.
* **Workflow**: a FastAPI backend with a database-backed alert queue, live dashboard updates (Server-Sent Events), escalation along an on-call chain, staff authentication and an audit trail.

Every decision is explainable: the response lists each SNOMED code with the patient's words, every rule that fired with its rationale, and every point of the score.

---

## 3. Worked example: one booking request, end to end

Before the evaluation, here is one complete request as the system processes it.

> «Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս, սառը քրտինք։ Ջերմություն չունեմ։» (58 years old, diabetic)
> "My chest hurts badly, it spreads to my left arm, cold sweat. I don't have a fever."

| Step | Result |
|---|---|
| Language | Armenian |
| Findings | Chest pain **29857009** ← «կուրծքս ուժեղ ցավում» (*severe*, *radiating*); Excessive sweating **52613005** ← «քրտինք» |
| Negated | Fever **386661006**, by «չունեմ» ("I don't have") |
| Score | chest pain 60 + severe 14 + radiating 6 = 80; + burden 3.6; + rules: suspected ACS 12, radiating chest pain 8, chest pain with risk factors 6 → 109.6 → capped at **100** |
| Priority | **P1** |
| Routing | P1 → `EMERGENCY_INTERCEPT`: booking intercepted; patient told (in Armenian) to call 911 / 103; CRITICAL alert to the on-duty physician who speaks Armenian. The prototype does not trigger its low-confidence review flag for this input |

Every number above appears in the response the clinician sees.

---

## 4. Method

### 4.1 Data

| Corpus | Vignettes | Inputs | Used for |
|---|---:|---:|---|
| Development | 49 | 147 | building and tuning the lexicon and rules |
| **Held-out** | **25** | **75** | evaluation only |

The held-out vignettes cover all five levels (P1: 5, P2: 7, P3: 5, P4: 4, P5: 4 vignettes) and were written, translated and **frozen before** any of the changes reported here. A test fails if the file changes (SHA-256). Another test checks that no held-out sentence appears in the development data. The held-out set is deliberately not a pass/fail test, so there was no pressure to tune against it.

### 4.2 Reference labels

The **author** assigned each vignette a reference level using Manchester Triage System and ESI reasoning. There is one rater, and no clinician review. This is the main limitation (§7): all results are **agreement with author-assigned labels**.

### 4.3 Metrics

* **Agreement:** the predicted level equals the reference. Some development vignettes specify "at least P*n*"; the held-out set does not.
* **Under-triage** (predicted less urgent) and **over-triage**.
* **Urgent flagging:** reference P1/P2 inputs predicted P1/P2, reported with its numerator and denominator.
* **Linearly weighted Cohen's κ**, because the scale is ordinal.
* **Cross-language consistency:** vignettes with the same predicted level in all three languages.
* **Workflow consequence** of each disagreement: whether the booking is still intercepted, and with which alert priority.

**Confidence intervals.** The three versions of a vignette are not independent, so a per-input interval would be too narrow. All intervals are 95% percentile intervals from a **cluster bootstrap over vignettes** (10,000 rounds, fixed seed).

### 4.4 Systems compared

The default engine; the same engine **without any fuzzy fallback** (ablation); the engine with the **HuggingFace** fallback (its similarity threshold was tuned on the development corpus only); and a **keyword baseline** (substring matching of concept names, no negation, no rules). Version 1 of the project, measured on the same frozen set before this work, is reported for reference.

### 4.5 Reproducibility

`make evaluate` regenerates every table in §5 from the code (`scripts/evaluate.py` → `docs/evaluation.md`). That file records the commit, Python version, hardware and the exact commands. The numbers below come from an Apple M5 laptop, Python 3.13.

---

## 5. Results

### 5.1 Overall (held-out, 75 inputs)

| System | Agree | 95% CI | Under | Over | Urgent flagged | κw |
|---|---:|---:|---:|---:|---:|---:|
| **Default engine** | **61/75** | 66.7–94.7% | 11 | 3 | 35/36 | 0.87 |
| Ablation: no fuzzy fallback | 61/75 | 66.7–94.7% | 11 | 3 | 35/36 | 0.87 |
| Engine + HuggingFace fallback | 60/75 | 65.3–93.3% | 10 | 5 | 35/36 | 0.85 |
| Version 1 (before this work) | 32/75 | — | 38 | 5 | — | — |
| Keyword baseline | 17/75 | 10.7–36.0% | 53 | 5 | 11/36 | 0.15 |

On the development corpus, the default engine agrees on 147/147 inputs. That measures fit to data used for tuning, not generalisation.

### 5.2 Across languages

| Language | Agree | Under | Over |
|---|---:|---:|---:|
| Armenian | 21/25 | 3 | 1 |
| Russian | 20/25 | 4 | 1 |
| English | 20/25 | 4 | 1 |

* **23/25** vignettes received the **same** priority in all three languages. The two exceptions are both phrasing-specific: a Russian genitive age expression ("у ребёнка 6 недель") that is not parsed as age, and the English contraction "isn't drinking", which the lexicon does not recognise as a dehydration sign (it knows "not drinking"; the Russian «не пьёт» is recognised).
* **19/25** vignettes were classified correctly in all three languages.

Priority is therefore largely preserved across languages. Most errors are shared by all three versions of a vignette (a knowledge gap or a disputed label), not introduced by one language.

### 5.3 Confusion matrix

Rows = reference, columns = predicted (default engine):

| | P1 | P2 | P3 | P4 | P5 |
|---|---:|---:|---:|---:|---:|
| **P1** | **12** | 3 | 0 | 0 | 0 |
| **P2** | 0 | **20** | 0 | 1 | 0 |
| **P3** | 0 | 3 | **11** | 1 | 0 |
| **P4** | 0 | 0 | 0 | **6** | 6 |
| **P5** | 0 | 0 | 0 | 0 | **12** |

### 5.4 What happened to the bookings

§5.3 compares *priorities*. This section reports the routing **action the router actually took** for each input. That includes nurse-review holds, which a priority alone doesn't show. Each action is compared with the action the reference level implies.

**58/75** inputs received exactly the action their reference level implies. The other 17:

| Reference implies → router actually did | Inputs | Vignettes | Why |
|---|---:|---|---|
| intercept + CRITICAL alert → **intercept + HIGH call-back** | 3 | self-reported heart attack (hy, ru, en) | predicted P2 (disputed label, see below); booking still intercepted |
| intercept + HIGH call-back → **standard slot** | 1 | infant with fever (ru) | age phrase «у ребёнка 6 недель» not parsed, so the infant rule doesn't fire → P4. **The one missed interception** |
| same-day slot + staff notice → standard slot | 1 | child dehydration (en) | "isn't drinking" not recognised → P4 |
| same-day slot + staff notice → **intercept + HIGH call-back** | 3 | renal colic (hy, ru, en) | predicted P2: unnecessary interception |
| standard slot → routine slot | 5 | back pain (ru, en); knee pain (hy, ru, en) | predicted P5 (disputed P4/P5 boundary) |
| standard slot → **hold for nurse review** | 1 | back pain (hy) | «գոտկատեղս» (lower back) is not in the lexicon, so nothing was recognised and the request was held rather than booked |
| routine slot → **hold for nurse review** | 3 | past history only (hy, ru, en) | priority correct (P5), but the only symptom is past history, so nothing current was recognised and the request was held by design |

Reading the table for safety:
* **Interception was lost once** (1 of 36 reference-urgent inputs). Three more urgent inputs stayed intercepted with a lower alert priority.
* **Four inputs were held for a nurse** instead of being booked. In each, the system recognised no current symptom. That is the intended response to uncertainty, and it is more conservative than the reference action. It also exposes one real lexicon gap (Armenian «գոտկատեղ»).
* The remaining differences give a later or earlier ordinary slot (6 inputs) or an unnecessary interception (3 inputs), which costs staff time rather than patient safety.

The missed interception is the most important finding for safety. The fix is local (an age pattern for the Russian genitive). It is reported here, not silently fixed, because the held-out set is not used for tuning.

**Disputed reference labels** (kept as frozen, discussed here). The self-reported heart attack was labelled P1, but ESI v4 places suspected acute coronary syndrome at level 2, which is the engine's output. The back and knee pain P4-vs-P5 boundary is a judgement call. If those labels were revised, the headline number would change, which is why the labels were not edited.

### 5.5 Default backend: evidence

| | Agree | Differs from default on | Per-call time (p50 / p95) | Setup |
|---|---:|---|---:|---|
| Default (char-n-gram fallback) | 61/75 | — | 1.1 / 4.1 ms | pure Python |
| No fuzzy fallback | 61/75 | 0 inputs | 0.5 / 0.8 ms | pure Python |
| HuggingFace MiniLM fallback | 60/75 | 2 inputs, both false matches | 5.6 / 11.3 ms | PyTorch + ~470 MB model, ~3 s load |

On held-out data the lexicon does the work: removing the fuzzy fallback changes nothing. The HuggingFace variant's one fewer under-triage comes from a false match that pushed back pain from P5 to P3 (also wrong). It also adds a false alarm on a mild rash. The default stays the regex-semantic engine with the char-n-gram fallback. It agrees on one more input (61/75 vs 60/75, within noise; the variant that ties the default is the no-fuzzy ablation), has no false matches here, is about 5× faster, needs no model, and handles typos the embedding model misses (tested).

### 5.6 System-level checks

Measured on one uvicorn process with SQLite, client and server on the same laptop:

| Check | Result |
|---|---|
| 550 concurrent HTTP requests (400 triage + 150 bookings, concurrency 50) | 0 errors; ~365–460 requests/s |
| Booking request → alert visible on a live dashboard (under that load) | p50 ≈ 0.1 s, p95 ≈ 0.55 s |
| 100 urgent bookings with 10 dashboards connected | every alert delivered to every dashboard |
| 4 clinicians acknowledge the same alert simultaneously | exactly one acknowledgement recorded |
| Server restart with an emergency alert pending (Docker + PostgreSQL) | alert recovered and escalated on schedule |

---

## 6. Reliability of the workflow

Classification is only useful if the action it triggers happens. Three engineering properties support that, each covered by an automated test:

1. **No lost alerts.** An intercepted booking, its alert and their audit entries are written in **one database transaction**. The alert is queued for dispatch only after that commit. If the process stops before the commit, nothing is stored. If it stops after, start-up recovery re-queues the stored alert. An earlier version wrote these separately, and a review of the documentation found the gap: a crash in between could leave a booking that told the patient staff had been alerted, with no alert. It is now fixed and tested.
2. **Escalation.** An alert not acknowledged before its deadline (a configurable demo setting) moves to the next rank of the on-call chain. An alert raised while nobody is on duty is delivered when someone starts a shift.
3. **Concurrency safety.** Every alert change is version-checked (optimistic locking), so an acknowledgement can never be overwritten by a dispatch that started earlier.

---

## 7. Limitations and threats to validity

* **Single-author labels and corpora.** All reference levels and both corpora were written by the author. The results are agreement with those labels. Clinician labelling with inter-rater agreement is the necessary next step.
* **Small held-out set.** With 25 vignettes the intervals are wide (≈ ±14 points), and differences of one or two inputs between systems are within noise.
* **Written vignettes, not real messages.** Real messages are longer, noisier and often transliterated ("bolit golova"), which is not handled.
* **Design choices, not clinical standards.** The thresholds, weights, routing table and acknowledgement deadlines are the project's own and are demo settings.
* **Regulatory status.** Software that influences care decisions would likely be regulated as a medical device; this prototype has not been assessed for that.

---

## 8. Conclusion

On held-out vignettes, Shtap's priority agreed with author-assigned reference levels on 61 of 75 inputs, and it was consistent across Armenian, Russian and English for 23 of 25 vignettes. Errors rarely changed the booking workflow in a dangerous direction. 58 of 75 requests received exactly the booking action their reference level implies. Of 36 reference-urgent inputs, one lost its interception and three kept it with a lower alert priority. Four requests with no recognised current symptom were held for a nurse rather than booked. The one missed interception is a parsing gap that can be fixed. The system's main contribution is the end-to-end workflow: an explainable multilingual classification that reliably changes what happens to a booking and who is alerted, including when no one responds. Its clinical value remains unproven until it is tested against independent clinician labels.

---

## References

Full list with editions: [HOW_IT_WORKS.md §19](HOW_IT_WORKS.md#19-references). Key sources: SNOMED CT International Edition; Chapman et al., NegEx (J Biomed Inform 2001); Reimers & Gurevych, multilingual sentence embeddings (EMNLP 2020) and the `paraphrase-multilingual-MiniLM-L12-v2` model; Manchester Triage System, 3rd ed. (2014); ESI v4 (AHRQ); NICE NG51, NG143, CG176/NG232, CG84; Kothari et al., Cincinnati Prehospital Stroke Scale (1999); WAO Anaphylaxis Guidance (2020); SIGN 158 asthma (2019); ILAE status epilepticus definition (Trinka et al. 2015); WHO PPH recommendations (2012); Efron & Tibshirani (1993), bootstrap; Cohen (1968), weighted kappa.

## Appendices (in the technical guide)

| Appendix | Section of [HOW_IT_WORKS.md](HOW_IT_WORKS.md) |
|---|---|
| A. Architecture and layers | §3 |
| B. Repository map (every file) | §4 |
| C. Knowledge base: ontology, lexicon, rules | §6 |
| D. NLP pipeline details | §7 |
| E. Scoring formula and safety floors | §8 |
| F. Routing, alerting, escalation | §9 |
| G. Data model and concurrency | §10 |
| H. API endpoint reference | §11 |
| I. Security model | §12 |
| J. Configuration | §13 |
| K. Frontend | §14 |
| L. Test suites | §15 |
| M. Full generated results | [evaluation.md](evaluation.md) |
