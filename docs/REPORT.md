# Shtap: Multilingual Triage that Changes What Happens to a Booking

**How well does Shtap preserve triage priority across Armenian, Russian and English, and where do its errors affect booking decisions?**

| | |
|---|---|
| **Authors** | Vahe Sardaryan, Ani Hayrapetyan |
| **Institution** | Université Française en Arménie (UFAR), Yerevan |
| **Course** | Project S5 |
| **Supervisor** | Varazdat Avetisyan, PhD |
| **Date** | December 2026 |
| **Code and live demo** | https://github.com/vaheSardaryan-staff/project-shtap · https://shtap.doq.am |

*Course project report. The full technical guide is [HOW_IT_WORKS.md](HOW_IT_WORKS.md) (appendices); generated results are in [evaluation.md](evaluation.md).*

---

## Abstract

Shtap reads short symptom descriptions written in Armenian, Russian or English. It maps them to SNOMED CT concepts, assigns an explainable priority from P1 (immediate) to P5 (non-urgent), and uses that priority to change the booking workflow: urgent requests are intercepted and on-duty staff are alerted through a priority queue with escalation.

We evaluated it on a held-out set of 25 clinical vignettes, each written in all three languages (75 inputs), frozen before development of the version reported here. The prototype's priority **agreed with author-assigned reference levels on 61/75 inputs** (95% CI 66.7–94.7%, resampling whole vignettes). 23/25 vignettes received the same priority in all three languages, and 19/25 agreed with the reference in all three. Of 36 inputs the reference marks as urgent (P1/P2), 35 were flagged P1/P2. In workflow terms, 3 of these were P1 cases routed as P2: the booking was still intercepted, but with a HIGH rather than a CRITICAL alert. One input (a Russian phrasing of an infant's age) was not intercepted. Overall, 58/75 requests received exactly the booking action their reference level implies. Four others were held for nurse review because no current symptom was recognised. Armenian and Russian typed in Latin letters are also read: on 62 development inputs, each received the same priority as its native-script original. A pre-defence adversarial review then found 16 inputs rated too low (a gunshot wound at P4, among others); 12 were gaps and are fixed and kept as regression tests, the other 4 follow deliberate rules, and the held-out result is unchanged (§6.8).

These figures measure agreement with labels assigned by the authors on written vignettes. They are not a clinical validation.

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

## 2. Related work

**Triage scales.** Emergency departments prioritise patients with five-level scales such as the Manchester Triage System (MTS) [1] and the Emergency Severity Index (ESI) [2]. Both are applied by trained staff during a face-to-face assessment that includes vital signs. A systematic review of 66 studies covering 33 triage systems judged their ability to identify high- and low-urgency patients moderate to good, but highly variable [3]. Shtap borrows the five-level structure and the reasoning style of MTS and ESI, but it works before any contact, from a written description alone. Its levels are therefore not MTS or ESI levels.

**Symptom checkers.** Online symptom checkers give patients triage advice from self-reported symptoms. An audit of 23 symptom checkers on 45 standardised patient vignettes found appropriate triage advice in 80% of emergent cases, 55% of non-emergent cases and 33% of self-care cases, and concluded that the advice is generally risk-averse [4]. That study evaluated against written vignettes with reference dispositions, which is the method used here (§5). Unlike those tools, Shtap does not leave the decision with the patient: its output changes what happens to a booking and alerts staff.

**Clinical concept extraction.** Mapping free text to standard terminologies is a long-standing clinical NLP task. MetaMap [5] and cTAKES [6] map English clinical text to UMLS and SNOMED CT [7] concepts. NegEx [8] and its extension ConText [9] decide, from trigger terms and their scopes, whether a finding is negated, historical or about someone else. Shtap's negation and temporality steps follow this trigger-and-scope design, adapted to Armenian, Russian and English. These tools target English clinical notes. To our knowledge there is no comparable public tool and no labelled triage corpus for Armenian, which is why Shtap uses a hand-built trilingual lexicon (ADR-0001). Multilingual sentence embeddings [10, 11] are an alternative that needs no lexicon; §6.5 compares one as a fallback.

---

## 3. System in brief

```mermaid
flowchart LR
  T["Patient text<br/>hy · ru · en<br/>(also hy / ru in Latin letters)"] --> N["NLP<br/>normalise · language ID ·<br/>lexicon matchers · negation · temporality"]
  N --> F["SNOMED CT findings<br/>+ modifiers, age, pregnancy"]
  F --> I["Rule inference<br/>weights + 64 rules + safety floors"]
  I --> P["Priority P1–P5 + score breakdown<br/>+ review flag if uncertain"]
  P --> R{"Router"}
  R -- "P1" --> A["Intercept<br/>+ CRITICAL alert"]
  R -- "P2" --> B["Intercept<br/>+ HIGH call-back"]
  R -- "P3–P5 with review flag<br/>(nothing recognised, low confidence,<br/>urgent result from a fuzzy match)" --> H["Hold for nurse review<br/>+ NORMAL alert"]
  R -- "P3" --> C["Same-day slot<br/>+ NORMAL staff notice"]
  R -- "P4 / P5" --> D["Standard / routine slot"]
  A & B & H & C --> Q[["Priority queue → on-duty clinician<br/>escalates if not acknowledged"]]
```

* **Language understanding** is a deterministic, rule-based pipeline: morphological stems combined by phrase and order-free proximity matchers, NegEx-style negation [8, 9] adapted to three languages, past-history detection, and a semantic fallback for typos. Its default backend compares character n-grams, so it is called the *fuzzy fallback* below. Text in Latin letters is also read as romanized Armenian and Russian, and the reading the lexicon understands best is kept. An optional HuggingFace sentence-embedding fallback (`paraphrase-multilingual-MiniLM-L12-v2` [10, 11]) is implemented and compared in §6.5.
* **Knowledge** lives in three versioned YAML files: a 64-concept SNOMED CT subset [7] (codes validated by check digit), a trilingual lexicon, and 64 rules, each with a written clinical rationale. About a third of the rationales name the guideline or scale they follow (MTS, ESI, NICE, WHO, ESC, BTS, FAST) [12–23]; the rest are the authors' summaries of standard emergency practice. The scoring scheme, thresholds and routing are **this project's design**, informed by MTS [1] and ESI [2] but not taken from them. They are not clinically validated.
* **Uncertain input is never auto-booked.** If no symptom is recognised, extraction confidence is low, or an urgent result depends on a fuzzy match, a P3–P5 request is **held for a nurse** instead of receiving a slot. P1/P2 requests are intercepted regardless.
* **Workflow**: a FastAPI backend with a database-backed alert queue, live dashboard updates (Server-Sent Events), escalation along an on-call chain, staff authentication and an audit trail.

Every decision is explainable: the response lists each SNOMED code with the patient's words, every rule that fired with its rationale, and every point of the score.

---

## 4. Worked example: one booking request, end to end

Before the evaluation, here is one complete request as the system processes it.

> «Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս, սառը քրտինք։ Ջերմություն չունեմ։» (58 years old, diabetic)
> "My chest hurts badly, it spreads to my left arm, cold sweat. I don't have a fever."

| Step | Result |
|---|---|
| Language | Armenian |
| Findings | Chest pain **29857009** ← «կուրծքս ուժեղ ցավում» (*severe*, *radiating*); Excessive sweating **52613005** ← «քրտինք» |
| Negated | Fever **386661006**, by «չունեմ» ("I don't have") |
| Score | chest pain 60 + severe 14 + radiating 6 = 80; + burden 3.6; + rules: suspected ACS 12, radiating chest pain 8, chest pain with risk factors 6 → 109.6 → capped at **100**. A fourth rule (chest pain in an adult aged 35 or over) sets a P2 floor and adds no points |
| Priority | **P1** |
| Routing | P1 → `EMERGENCY_INTERCEPT`: booking intercepted; patient told (in Armenian) to call 911 / 103; CRITICAL alert to the on-duty physician who speaks Armenian. The prototype does not trigger its low-confidence review flag for this input |

Every number above appears in the response the clinician sees.

---

## 5. Method

### 5.1 Data

| Corpus | Vignettes | Inputs | Used for |
|---|---:|---:|---|
| Development | 49 | 147 | building and tuning the lexicon and rules |
| Romanized (development) | 31 | 62 | building the Latin-letter reader (Armenian and Russian) |
| **Held-out** | **25** | **75** | evaluation only |

The held-out vignettes cover all five levels (P1: 5, P2: 7, P3: 5, P4: 4, P5: 4 vignettes) and were written, translated and **frozen before** any of the changes reported here. A test fails if the file changes (SHA-256). Another test checks that no held-out sentence appears in the development data. The held-out set is deliberately not a pass/fail test, so there was no pressure to tune against it.

The held-out sentences were never used for tuning, but the held-out set did influence development indirectly. Version 1 was scored on it first, and the development corpus was then written to cover the phenomena behind v1's failures (choking, postpartum bleeding, past history, patient-named diagnoses and others). About half of the held-out vignettes therefore have a development counterpart of the same phenomenon, in different words. The v1 → v2 comparison in §6.1 is optimistic for that reason (§8).

All vignettes were written by the authors. No real patient messages were used (see Statements).

### 5.2 Reference labels

The **authors** assigned each vignette a reference level using Manchester Triage System [1] and ESI [2] reasoning. No independent rater or clinician reviewed the labels, so no inter-rater agreement can be reported. This is the main limitation (§8): all results are **agreement with author-assigned labels**.

### 5.3 Metrics

* **Agreement:** the predicted level equals the reference. Some development vignettes specify "at least P*n*"; the held-out set does not.
* **Under-triage** (predicted less urgent) and **over-triage**.
* **Urgent flagging:** reference P1/P2 inputs predicted P1/P2, reported with its numerator and denominator.
* **Linearly weighted Cohen's κ** [24], because the scale is ordinal.
* **Cross-language consistency:** vignettes with the same predicted level in all three languages.
* **Workflow consequence** of each disagreement: whether the booking is still intercepted, and with which alert priority.

**Confidence intervals.** The three versions of a vignette are not independent, so a per-input interval would be too narrow. All intervals are 95% percentile intervals from a **cluster bootstrap over vignettes** [25] (10,000 rounds, fixed seed).

### 5.4 Systems compared

The default engine; the same engine **without any fuzzy fallback** (ablation); the engine with the **HuggingFace** fallback (its similarity threshold was tuned on the development corpus only); and a **keyword baseline** (substring matching of concept names, no negation, no rules). **Version 1** (v1) is the project's first working version (commit `dd5897b`); it was measured on the same frozen set before any of the changes reported here. **This work** means those changes, which produced the version evaluated in this report (v2). v1 is reported for reference.

### 5.5 Reproducibility

`make evaluate` regenerates every table in §6 from the code (`scripts/evaluate.py` → `docs/evaluation.md`). That file records the commit, Python version, hardware and the exact commands. The numbers below come from an Apple M5 laptop, Python 3.13. The accuracy figures are deterministic; per-call timings vary slightly from run to run.

---

## 6. Results

### 6.1 Overall (held-out, 75 inputs)

| System | Agree | 95% CI | Under | Over | Urgent flagged | κw |
|---|---:|---:|---:|---:|---:|---:|
| **Default engine** | **61/75** | 66.7–94.7% | 11 | 3 | 35/36 | 0.87 |
| Ablation: no fuzzy fallback | 61/75 | 66.7–94.7% | 11 | 3 | 35/36 | 0.87 |
| Engine + HuggingFace fallback | 60/75 | 65.3–93.3% | 10 | 5 | 35/36 | 0.85 |
| Version 1 (before this work) | 32/75 | — | 38 | 5 | — | — |
| Keyword baseline | 17/75 | 10.7–36.0% | 53 | 5 | 11/36 | 0.15 |

On the development corpus, the default engine agrees on 147/147 inputs. That measures fit to data used for tuning, not generalisation.

### 6.2 Across languages

| Language | Agree | Under | Over |
|---|---:|---:|---:|
| Armenian | 21/25 | 3 | 1 |
| Russian | 20/25 | 4 | 1 |
| English | 20/25 | 4 | 1 |

* **23/25** vignettes received the **same** priority in all three languages. The two exceptions are both phrasing-specific: a Russian genitive age expression ("у ребёнка 6 недель") that is not parsed as age, and the English contraction "isn't drinking", which the lexicon does not recognise as a dehydration sign (it knows "not drinking"; the Russian «не пьёт» is recognised).
* **19/25** vignettes agreed with the reference in all three languages.

Priority is therefore largely preserved across languages. Most errors are shared by all three versions of a vignette (a knowledge gap or a disputed label), not introduced by one language.

### 6.3 Confusion matrix

Rows = reference, columns = predicted (default engine):

| | P1 | P2 | P3 | P4 | P5 |
|---|---:|---:|---:|---:|---:|
| **P1** | **12** | 3 | 0 | 0 | 0 |
| **P2** | 0 | **20** | 0 | 1 | 0 |
| **P3** | 0 | 3 | **11** | 1 | 0 |
| **P4** | 0 | 0 | 0 | **6** | 6 |
| **P5** | 0 | 0 | 0 | 0 | **12** |

### 6.4 What happened to the bookings

§6.3 compares *priorities*. This section reports the routing **action the router actually took** for each input. That includes nurse-review holds, which a priority alone doesn't show. Each action is compared with the action the reference level implies.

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
* **One more under-triage matters for safety.** The English child-dehydration vignette ("isn't drinking") received a standard slot instead of a same-day slot with a staff notice, so nobody at the clinic was told.
* The remaining differences give a later ordinary slot (5 inputs) or an unnecessary interception (3 inputs), which cost the patient time or the staff effort rather than patient safety.

The missed interception is the most important finding for safety. The fix is local (an age pattern for the Russian genitive). It is reported here, not silently fixed, because held-out results are not used for tuning.

**Disputed reference labels** (kept as frozen, discussed here). The self-reported heart attack was labelled P1, but ESI v4 [2] places suspected acute coronary syndrome at level 2, which is the engine's output. The back and knee pain P4-vs-P5 boundary is a judgement call. If those labels were revised, the headline number would change, which is why the labels were not edited.

### 6.5 Default backend: evidence

| | Agree | Differs from default on | Per-call time (p50 / p95) | Setup |
|---|---:|---|---:|---|
| Default (char-n-gram fallback) | 61/75 | — | ≈ 1.3 / 4.4 ms | pure Python |
| No fuzzy fallback | 61/75 | 0 inputs | ≈ 0.6 / 1.0 ms | pure Python |
| HuggingFace MiniLM fallback | 60/75 | 2 inputs, both false matches | ≈ 6–7 / 13–15 ms | PyTorch + ~470 MB model, 3–5 s load |

Timings are rounded across runs; the exact values of the last run are in [evaluation.md](evaluation.md) §6.

On held-out data the lexicon does the work: removing the fuzzy fallback changes nothing. The HuggingFace variant's one fewer under-triage comes from a false match that pushed back pain from P5 to P3 (also wrong). It also adds a false alarm on a mild rash. The default stays the regex-semantic engine with the char-n-gram fallback. It agrees on one more input (61/75 vs 60/75, within noise; the variant that ties the default is the no-fuzzy ablation), has no false matches here, is about 5× faster, needs no model, and handles typos the embedding model misses (tested).

### 6.6 Romanized input

Patients often type Armenian and Russian in Latin letters ("glukhs cavum e", "bolit golova"). Shtap reads Latin text both as English and as romanized Armenian and Russian, and keeps the reading the lexicon understands best ([HOW_IT_WORKS.md](HOW_IT_WORKS.md) §7.2a).

| Check (romanized development corpus) | Result |
|---|---:|
| Read in the right language | 62/62 |
| Same priority as the native-script original | 62/62 |
| English inputs still read as English (all three corpora, held-out included) | 74/74 |

These sentences were written while the reader was being built, so this measures fit, not generalisation. There is no held-out romanized corpus.

### 6.7 System-level checks

Measured on one uvicorn process with SQLite, client and server on the same laptop (`scripts/load_test.py`):

| Check | Result |
|---|---|
| 550 concurrent HTTP requests (400 triage + 150 bookings, concurrency 50) | 0 errors; ~320–460 requests/s (varies by run) |
| Booking request → alert visible on a live dashboard (under that load) | p50 ≈ 0.1 s, p95 ≈ 0.55 s |
| 100 urgent bookings with 10 dashboards connected | every alert delivered to every dashboard |
| 4 clinicians acknowledge the same alert simultaneously | exactly one acknowledgement recorded |
| Server restart with an emergency alert pending (Docker + PostgreSQL, checked manually) | alert recovered and escalated on schedule |

### 6.8 Adversarial review before the defence

After this evaluation, a pre-defence adversarial review ran 53 inputs a sceptical examiner might try: stab and gunshot wounds, falls, overdoses, postpartum bleeding, everyday phrasings such as "my heart hurts", and harmless look-alikes. 16 came back less urgent than expected. The worst were "gunshot wound to the chest" and "stabbed in the stomach" (P4: stab and gunshot wounds were plain *injury*), "I took a whole bottle of pills" (P5: the phrasing was not in the lexicon, and the fuzzy fallback matched "pills" to *chills*), and "severe bleeding after giving birth 2 weeks ago" (P5: "2 weeks ago" was read as dating the bleeding, not the birth).

Lexicon 2.1.0 and rules r3 fix 12 of the 16:
* two mechanism-of-injury modifiers with their own rules: penetrating (stab, gunshot) → P1, and high-energy (a fall from a height, struck by a vehicle) → P2;
* more overdose phrasings in all three languages, and "pills" and "tablets" barred from fuzzy matching;
* a recent time phrase ("2 weeks ago") next to a birth or an operation now dates that event, not the symptom; "years ago" is still read as past history;
* "my heart hurts" / «болит сердце» / «սիրտս ցավում է» read as chest pain, plus a few word-order gaps (Armenian "can't breathe", a Russian arm-numbness phrasing, an asthma inhaler that "isn't helping").

The other 4 are deliberate rules, not gaps: a self-reported heart attack (ESI level 2, as discussed in §6.4), and choking or facial swelling without breathing difficulty (P2, as set by their rules). Each fixed case, with look-alikes that must stay low ("a stabbing headache", two paracetamol tablets, an operation three years ago), is in `tests/data/adversarial_cases.yaml`: 14 vignettes × 3 languages, all 42 agree, and the same level in every language is a test. The held-out results above are unchanged (61/75, the same 14 disagreements). These cases were written after seeing the failures and were used to fix them, so they measure fit, not generalisation; the frozen held-out set was not touched.

---

## 7. Reliability of the workflow

Classification is only useful if the action it triggers happens. Three engineering properties support that, each covered by an automated test:

1. **No lost alerts.** An intercepted booking, its alert and their audit entries are written in **one database transaction**. The alert is queued for dispatch only after that commit. If the process stops before the commit, nothing is stored. If it stops after, start-up recovery re-queues the stored alert. An earlier version wrote these separately, and a review of the documentation found the gap: a crash in between could leave a booking that told the patient staff had been alerted, with no alert. It is now fixed and tested.
2. **Escalation.** An alert not acknowledged before its deadline (a configurable demo setting) moves to the next rank of the on-call chain. An alert raised while nobody is on duty is delivered when someone starts a shift.
3. **Concurrency safety.** Every alert change is version-checked (optimistic locking), so an acknowledgement can never be overwritten by a dispatch that started earlier.

---

## 8. Limitations and threats to validity

* **Author-assigned labels and corpora.** All reference levels and both corpora were written by the two authors, and no independent rater or clinician reviewed them. The results are agreement with those labels. Clinician labelling with inter-rater agreement is the necessary next step.
* **Indirect use of the held-out set.** Its sentences were never used for tuning, but v1's failures on it decided which phenomena the development corpus covers (§5.1). The v1 → v2 gain is therefore optimistic. The v2 figures are less affected: no held-out sentence was used, and v2's own held-out errors are reported here rather than fixed.
* **Small held-out set.** With 25 vignettes the intervals are wide (≈ ±14 points), and differences of one or two inputs between systems are within noise.
* **Written vignettes, not real messages.** Real messages are longer and noisier. Romanized input is handled, but it was measured only on a development set written by the authors (§6.6), and real romanization varies more.
* **Design choices, not clinical standards.** The thresholds, weights, routing table and acknowledgement deadlines are the project's own and are demo settings.
* **Regulatory status.** Software that influences care decisions would likely be regulated as a medical device; this prototype has not been assessed for that.

---

## 9. Future work

* **Independent labels.** A cheap first step: each author re-labels the held-out vignettes independently, and the report gives the inter-rater κ between the two. The real step: clinicians label a new corpus, with inter-rater agreement, before any clinical claim.
* **Real messages.** A new held-out corpus of real (anonymised, consented) booking messages, including romanized ones.
* **Broader coverage.** The adversarial review (§6.8) found gaps that a fixed corpus did not, and they were fixed. Measuring how well such fixes generalise needs a fresh held-out set written by someone else, never the frozen one. A standing red-team set, extended before every release, would make this routine.
* **Terminology.** A SNOMED CT licence and a terminology server (FHIR `$lookup`) instead of the hand-curated subset.
* **Operations.** Alembic schema migrations; Redis or PostgreSQL LISTEN/NOTIFY for the event bus and queue, so that more than one API process can run.

---

## 10. Conclusion

On held-out vignettes, Shtap's priority agreed with author-assigned reference levels on 61 of 75 inputs, and it was consistent across Armenian, Russian and English for 23 of 25 vignettes. Errors rarely changed the booking workflow in a dangerous direction. 58 of 75 requests received exactly the booking action their reference level implies. Of 36 reference-urgent inputs, one lost its interception and three kept it with a lower alert priority. Four requests with no recognised current symptom were held for a nurse rather than booked. The one missed interception is a parsing gap that can be fixed. The system's main contribution is the end-to-end workflow: an explainable multilingual classification that reliably changes what happens to a booking and who is alerted, including when no one responds. Its clinical value remains unproven until it is tested against independent clinician labels.

---

## Statements

**Author contributions.** Both authors contributed equally to the design, implementation, corpora, reference labels and evaluation.

**Data and ethics.** No real patient data was collected or used, and no human participants were involved. Every vignette in the development, romanized and held-out corpora was written by the authors. The public demo at https://shtap.doq.am uses shared demo accounts and must not be used with real patient information.

**Code and data availability.** The code, all corpora and the evaluation script are in the repository (https://github.com/vaheSardaryan-staff/project-shtap). `make evaluate` regenerates every result table.

**Licence.** The code is released under the MIT licence. SNOMED CT® is a registered trademark of SNOMED International; the SNOMED CT content in the repository is not covered by the MIT licence.

---

## References

1. Manchester Triage Group. *Emergency Triage* (Manchester Triage System). 3rd ed. Chichester: Wiley-Blackwell; 2014.
2. Gilboy N, Tanabe P, Travers D, Rosenau AM. *Emergency Severity Index (ESI): A Triage Tool for Emergency Department Care, Version 4. Implementation Handbook 2012 Edition.* AHRQ Publication No. 12-0014. Rockville, MD: Agency for Healthcare Research and Quality; 2011.
3. Zachariasse JM, van der Hagen V, Seiger N, et al. Performance of triage systems in emergency care: a systematic review and meta-analysis. *BMJ Open* 2019;9(5):e026471.
4. Semigran HL, Linder JA, Gidengil C, Mehrotra A. Evaluation of symptom checkers for self diagnosis and triage: audit study. *BMJ* 2015;351:h3480.
5. Aronson AR. Effective mapping of biomedical text to the UMLS Metathesaurus: the MetaMap program. *Proc AMIA Symp* 2001:17–21.
6. Savova GK, Masanz JJ, Ogren PV, et al. Mayo clinical Text Analysis and Knowledge Extraction System (cTAKES): architecture, component evaluation and applications. *J Am Med Inform Assoc* 2010;17(5):507–513.
7. SNOMED International. *SNOMED CT International Edition.* https://www.snomed.org
8. Chapman WW, Bridewell W, Hanbury P, Cooper GF, Buchanan BG. A simple algorithm for identifying negated findings and diseases in discharge summaries. *J Biomed Inform* 2001;34(5):301–310.
9. Harkema H, Dowling JN, Thornblade T, Chapman WW. ConText: an algorithm for determining negation, experiencer, and temporal status from clinical reports. *J Biomed Inform* 2009;42(5):839–851.
10. Reimers N, Gurevych I. Making monolingual sentence embeddings multilingual using knowledge distillation. In: *Proceedings of EMNLP 2020.* ACL; 2020:4512–4525. Model: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`.
11. Wang W, Wei F, Dong L, Bao H, Yang N, Zhou M. MiniLM: deep self-attention distillation for task-agnostic compression of pre-trained transformers. In: *Advances in Neural Information Processing Systems 33 (NeurIPS 2020).* 2020.
12. Kothari RU, Pancioli A, Liu T, Brott T, Broderick J. Cincinnati Prehospital Stroke Scale: reproducibility and validity. *Ann Emerg Med* 1999;33(4):373–378.
13. Aroor S, Singh R, Goldstein LB. BE-FAST (Balance, Eyes, Face, Arm, Speech, Time): reducing the proportion of strokes missed using the FAST mnemonic. *Stroke* 2017;48(2):479–481.
14. Byrne RA, Rossello X, Coughlan JJ, et al. 2023 ESC Guidelines for the management of acute coronary syndromes. *Eur Heart J* 2023;44(38):3720–3826.
15. Blatchford O, Murray WR, Blatchford M. A risk score to predict need for treatment for upper-gastrointestinal haemorrhage. *Lancet* 2000;356(9238):1318–1321.
16. National Institute for Health and Care Excellence. *Sepsis: recognition, diagnosis and early management* (NG51). London: NICE; 2016.
17. National Institute for Health and Care Excellence. *Fever in under 5s: assessment and initial management* (NG143). London: NICE; 2019.
18. National Institute for Health and Care Excellence. *Head injury: assessment and early management* (CG176). London: NICE; 2014. Replaced by NG232 (2023).
19. National Institute for Health and Care Excellence. *Diarrhoea and vomiting caused by gastroenteritis in under 5s: diagnosis and management* (CG84). London: NICE; 2009.
20. Cardona V, Ansotegui IJ, Ebisawa M, et al. World Allergy Organization anaphylaxis guidance 2020. *World Allergy Organ J* 2020;13(10):100472.
21. British Thoracic Society, Scottish Intercollegiate Guidelines Network. *British guideline on the management of asthma* (SIGN 158). Edinburgh: SIGN; 2019, revised 2024. Its acute-asthma section, which the rules use, remains current; diagnosis and chronic management are now covered by BTS/NICE/SIGN NG245 (2024).
22. Trinka E, Cock H, Hesdorffer D, et al. A definition and classification of status epilepticus: report of the ILAE Task Force on Classification of Status Epilepticus. *Epilepsia* 2015;56(10):1515–1523.
23. World Health Organization. *WHO recommendations for the prevention and treatment of postpartum haemorrhage.* Geneva: WHO; 2012.
24. Cohen J. Weighted kappa: nominal scale agreement with provision for scaled disagreement or partial credit. *Psychol Bull* 1968;70(4):213–220.
25. Efron B, Tibshirani RJ. *An Introduction to the Bootstrap.* New York: Chapman & Hall; 1993.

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
