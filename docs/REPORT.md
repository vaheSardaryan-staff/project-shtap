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

Shtap reads short symptom descriptions written in Armenian, Russian or English. It maps them to SNOMED CT concepts (a subset verified against the International Edition, whose IS-A hierarchy the rules use), assigns an explainable priority from P1 (immediate) to P5 (non-urgent), and uses that priority to change the booking workflow: urgent requests are intercepted and on-duty staff are alerted through a priority queue with escalation.

We evaluated it on a held-out set of 25 clinical vignettes, each written in all three languages (75 inputs), written by the authors and kept out of tuning. The prototype's priority **agreed with author-assigned reference levels on 61/75 inputs** (95% CI 66.7–94.7%, resampling whole vignettes). 23/25 vignettes received the same priority in all three languages, and 19/25 agreed with the reference in all three. Of 36 inputs the reference marks as urgent (P1/P2), 35 were flagged P1/P2. In workflow terms, 3 of these were P1 cases routed as P2: the booking was still intercepted, but with a HIGH rather than a CRITICAL alert. One input (a Russian phrasing of an infant's age) was not intercepted. Overall, 58/75 requests received exactly the booking action their reference level implies. Four others were held for nurse review because no current symptom was recognised. Armenian and Russian typed in Latin letters are also read: on 62 development inputs, each received the same priority as its native-script original. A pre-defence adversarial review then found 16 inputs rated too low (a gunshot wound at P4, among others); 12 were gaps and are fixed and kept as regression tests, the other 4 follow deliberate rules, and the held-out result is unchanged (§6.8). A second review, with 75 inputs a clinician might type, found 16 more disagreements, among them a fall followed by numb legs at P4, overdoses stated as a number of tablets not recognised, and a father's fatal heart attack treated as the patient's; they are fixed, and the held-out and external results are unchanged (§6.12). After the evaluation, the two real phrasing gaps it exposed, including the missed interception, were fixed and disclosed. The blind figures above remain the result (§6.9). A third review found classic red flags rated too low (a rash that does not fade under a glass at P4, "my neck is *very* stiff" with fever at P4, wheezing after a bee sting at P3) and that one typing error lowered urgency on 22 of the 75 held-out inputs; these are fixed, a typo layer now corrects one-letter slips (one typo lowers urgency on 2), every rule has a test, and the held-out and external results are unchanged (§6.14). That review also showed that the held-out set shaped the lexicon more than first reported: 16 patterns written with it match its wording. Its figures therefore measure fit to wording the authors had seen; the blind external benchmark below is the figure for generalisation.

Because that set is small and the authors wrote it, Shtap was also run once, under a protocol fixed in advance, on the 45 published, physician-labelled vignettes used since 2015 to audit symptom checkers [4], in English and in Russian and Armenian translation (§6.10). Its triage matched the published level on **59% of the 135 inputs** (95% CI 47–72%), against 53% for 22 symptom checker apps and 61% for 91 laypeople on the same vignettes [28, 29]. It was the most accurate of the three on non-emergency cases (82%), but it **recognised fewer emergencies than either** (53%, against 57% and 67%), and 8 of the 45 emergency inputs received an ordinary appointment with no alert. The gaps it exposed were then fixed and tested on new development sentences (§6.11). Re-run on the same vignettes, which is no longer blind, the current code matches 76% and recognises 80% of emergencies, and books none of them without an alert; the blind 59% remains the result. Plain ChatGPT, given the same cases, was more accurate on the physicians' vignettes (81% against 76%) but changed 18 of 210 answers when asked again, six of them across the line between intercepting and booking; Shtap changed none (§6.13).

On 44 posts in which real people described their own symptoms, with levels set by two physicians (RepVig [30]), the blind run agreed on **41%** (95% CI 26–57%), against 62% for laypeople, 68% for symptom-checker apps and 68% for LLMs; it intercepted both emergencies. After fixing what it found, 57% (not blind) (§6.16).

The held-out figures measure agreement with labels assigned by the authors; the external figures use physicians' labels but are still written vignettes; the RepVig posts are real but few. None is a clinical validation.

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

**Large language models.** General-purpose large language models (LLMs) can assign triage levels from text with no task-specific training. Asked which of two emergency-department patients was more acute, GPT-4 was right in 89% of 10,000 pairs [40]. On 124 vignettes labelled with MTS, GPT-4-based ChatGPT agreed with trained raters about as well as untrained doctors did, and it tended to over-triage [41]. Two 2026 studies are more cautious about direct patient use. In a preregistered trial with 1,298 members of the public, people helped by an LLM chose the right course of action no more often than a control group, although the models alone did better [42]. ChatGPT Health under-triaged about half of the emergencies in a structured test of 60 scenarios [43]. An LLM also needs the patient's text to leave the clinic, and its answers can change between runs. For mapping text to SNOMED CT specifically, the 2024 SNOMED CT entity-linking challenge was won by a mainly dictionary-based system, narrowly ahead of an encoder-based and an LLM-based entry; its organisers concluded that data, more than architecture, limits performance [44]. Shtap therefore keeps the decision in explicit, versioned rules, and compares itself with ChatGPT on its own cases (§6.13).

---

## 3. System in brief

```mermaid
flowchart LR
  T["Patient text<br/>hy · ru · en<br/>(also hy / ru in Latin letters)"] --> N["NLP<br/>normalise · language ID ·<br/>lexicon matchers · negation · temporality"]
  N --> F["SNOMED CT findings<br/>+ modifiers, age, pregnancy"]
  F --> I["Rule inference<br/>weights + 102 rules + safety floors"]
  I --> P["Priority P1–P5 + score breakdown<br/>+ review flag if uncertain"]
  P --> R{"Router"}
  R -- "P1" --> A["Intercept<br/>+ CRITICAL alert"]
  R -- "P2" --> B["Intercept<br/>+ HIGH call-back"]
  R -- "P3–P5 with review flag<br/>(nothing recognised, low confidence,<br/>urgent result from a fuzzy match)" --> H["Hold for nurse review<br/>+ NORMAL alert"]
  R -- "P3" --> C["Same-day slot<br/>+ NORMAL staff notice"]
  R -- "P4 / P5" --> D["Standard / routine slot"]
  A & B & H & C --> Q[["Priority queue → on-duty clinician<br/>escalates if not acknowledged"]]
  Q --> O["Clinician: unanswered calls,<br/>then the outcome (loop closed)"]
```

* **Language understanding** is a deterministic, rule-based pipeline: morphological stems combined by phrase and order-free proximity matchers, NegEx-style negation [8, 9] adapted to three languages, past-history detection, a typo layer that corrects one-letter slips towards the lexicon's own words (§6.14), and a semantic fallback. The fallback's default backend compares character n-grams, so it is called the *fuzzy fallback* below. Text in Latin letters is also read as romanized Armenian and Russian, and the reading the lexicon understands best is kept. An optional HuggingFace sentence-embedding fallback (`paraphrase-multilingual-MiniLM-L12-v2` [10, 11], run as an int8 ONNX model without PyTorch) is implemented and compared in §6.5 and §6.9. Each backend's similarity threshold is chosen by a script on development data only (§6.9).
* **Knowledge** lives in three versioned YAML files: an 83-concept SNOMED CT subset [7] (codes validated by check digit and verified against the International Edition through a FHIR terminology server [26]; their IS-A hierarchy is stored, and rules can use subsumption [27]), a trilingual lexicon, and 102 rules, each with a written clinical rationale. Half of the rationales (53 of 102) name the guideline, scale or review they follow (MTS, ESI, NICE, WHO, WAO, ESC, BTS, FAST and others) [12–23, 56–58, 61–63]; the rest are the authors' summaries of standard emergency practice. The scoring scheme, thresholds and routing are **this project's design**, informed by MTS [1] and ESI [2] but not taken from them. They are not clinically validated.
* **Uncertain input is never auto-booked.** If no symptom is recognised, extraction confidence is low, or an urgent result depends on a fuzzy match, a P3–P5 request is **held for a nurse** instead of receiving a slot. P1/P2 requests are intercepted regardless.
* **Workflow**: a FastAPI backend with a database-backed alert queue, live dashboard updates (Server-Sent Events), escalation along an on-call chain, staff authentication and an audit trail. After acknowledging, the clinician logs unanswered calls and records the outcome, which closes the loop (§7).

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
| Routing | P1 → `EMERGENCY_INTERCEPT`: booking intercepted; patient told (in Armenian) to call 103 / 112; CRITICAL alert to the on-duty physician who speaks Armenian. The prototype does not trigger its low-confidence review flag for this input |

Every number above appears in the response the clinician sees.

---

## 5. Method

### 5.1 Data

| Corpus | Vignettes | Inputs | Used for |
|---|---:|---:|---|
| Development (at the blind run; now 71 × 3 = 213) | 49 | 147 | building and tuning the lexicon and rules |
| Romanized (development) | 31 | 62 | building the Latin-letter reader (Armenian and Russian) |
| **Held-out** | **25** | **75** | evaluation only |
| **External** (published, physician-labelled) | **45** | **135** | evaluation only, run once (§6.10) |

The held-out vignettes cover all five levels (P1: 5, P2: 7, P3: 5, P4: 4, P5: 4 vignettes). A test fails if the file changes (SHA-256). The file was committed together with the v2 lexicon (commit `5fd5972`), and the history before that commit was squashed when the repository was published, so git cannot show that it was frozen before v2 was written. Another test checks that no held-out sentence appears in the development data. The held-out set is deliberately not a pass/fail test, so there was no pressure to tune against it.

The held-out sentences never fed the tuned thresholds, but the held-out set did influence development. Version 1 was scored on it first, and the development corpus was then written to cover the phenomena behind v1's failures (choking, postpartum bleeding, past history, patient-named diagnoses and others). The influence was also direct: a third review found 16 lexicon patterns, added in the same commit as the file, that match held-out wording no development sentence contained (§6.14). The held-out figures therefore measure fit to wording the authors had seen, the v1 → v2 comparison in §6.1 is optimistic, and the blind external benchmark (§6.10) is the figure for generalisation (§8).

All vignettes except the external set were written by the authors. No real patient messages were used (see Statements).

### 5.2 Reference labels

The **authors** assigned each vignette a reference level using Manchester Triage System [1] and ESI [2] reasoning. No independent rater or clinician reviewed the labels, so no inter-rater agreement can be reported. This is the main limitation (§8): all results are **agreement with author-assigned labels**. The external set (§6.10) is the exception: its gold levels were assigned by physicians in the original study [4].

### 5.3 Metrics

* **Agreement:** the predicted level equals the reference. Some development vignettes specify "at least P*n*"; the held-out set does not.
* **Under-triage** (predicted less urgent) and **over-triage**.
* **Urgent flagging:** reference P1/P2 inputs predicted P1/P2, reported with its numerator and denominator.
* **Linearly weighted Cohen's κ** [24], because the scale is ordinal.
* **Cross-language consistency:** vignettes with the same predicted level in all three languages.
* **Workflow consequence** of each disagreement: whether the booking is still intercepted, and with which alert priority.

**Confidence intervals.** The three versions of a vignette are not independent, so a per-input interval would be too narrow. All intervals are 95% percentile intervals from a **cluster bootstrap over vignettes** [25] (10,000 rounds, fixed seed).

### 5.4 Systems compared

The default engine; the same engine **without any fuzzy fallback** (ablation); the engine with the **HuggingFace** fallback (its similarity threshold was tuned on the development corpus only); and a **keyword baseline** (substring matching of concept names, no negation, no rules). **Version 1** (v1) is the project's first working version (commit `dd5897b`); it was measured on the same frozen set before any of the changes reported here. **This work** means those changes, which produced the version evaluated in this report (v2). v1 is reported for reference. Separately, **plain ChatGPT** was given the held-out and external cases under the same five levels (§6.13).

### 5.5 Reproducibility

`make evaluate` regenerates every table in §6 from the code (`scripts/evaluate.py` → `docs/evaluation.md`). That file records the commit, Python version, hardware and the exact commands. The numbers below come from an Apple M5 laptop, Python 3.13. The accuracy figures are deterministic; per-call timings vary slightly from run to run.

---

## 6. Results

§6.1–6.8 report the **blind run** (commit `07d3fe2`: ontology subset 2.0, lexicon 2.1.0, rules r3), made before anyone had looked at its errors. §6.9 reports what changed afterwards and how the numbers moved.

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

The missed interception is the most important finding for safety. The fix is local (an age pattern for the Russian genitive). It was reported first rather than silently fixed. It has since been fixed and disclosed, and the blind figures stay the result (§6.9).

**Disputed reference labels** (kept as frozen, discussed here). The self-reported heart attack was labelled P1, but ESI v4 [2] places suspected acute coronary syndrome at level 2, which is the engine's output. The back and knee pain P4-vs-P5 boundary is a judgement call. If those labels were revised, the headline number would change, which is why the labels were not edited.

### 6.5 Default backend: evidence

| | Agree | Differs from default on | Per-call time (p50 / p95) | Setup |
|---|---:|---|---:|---|
| Default (char-n-gram fallback) | 61/75 | — | ≈ 1.3 / 4.4 ms | pure Python |
| No fuzzy fallback | 61/75 | 0 inputs | ≈ 0.6 / 1.0 ms | pure Python |
| HuggingFace MiniLM fallback | 60/75 | 2 inputs, both false matches | ≈ 6–7 / 13–15 ms | PyTorch + ~470 MB model, 3–5 s load (now int8 ONNX, 118 MB, < 1 s: §6.9) |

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
| 550 concurrent HTTP requests (400 triage + 150 bookings, concurrency 50) | 0 errors; ~290–330 requests/s (varies by run) |
| Booking request → alert visible on a live dashboard (under that load) | p50 ≈ 0.13 s, p95 ≈ 0.65–0.8 s |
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

The other 4 are deliberate rules, not gaps: a self-reported heart attack (ESI level 2, as discussed in §6.4), and choking or facial swelling without breathing difficulty (P2, as set by their rules). Each fixed case, with look-alikes that must stay low ("a stabbing headache", two paracetamol tablets, an operation three years ago), is in `tests/data/adversarial_cases.yaml`: 14 vignettes × 3 languages, all 42 agree, and the same level in every language is a test (37 × 3 = 111 after the second review, §6.12). The held-out results above are unchanged (61/75, the same 14 disagreements). These cases were written after seeing the failures and were used to fix them, so they measure fit, not generalisation; the frozen held-out set was not touched.

### 6.9 After the evaluation: fixes and checks

Four changes followed the blind run. Each is disclosed here because it touches the held-out set or the knowledge base.

**Two held-out errors fixed (lexicon 2.2.0).** Both were real phrasing gaps, not disputed labels: the Russian possessive age «у моего ребёнка 6 недель» (the one missed interception) and the English contraction "isn't drinking". The patterns were generalised (the «у + genitive» form for weeks and months, and "isn't / hasn't been drinking"). The tests are new development sentences, not the held-out ones (two vignettes added, so the development corpus is now 51 × 3). A third gap found while doing this, «машина сломалась» ("the car broke") read as an injury, was also fixed. The current code agrees on **63/75** held-out inputs (9 under-triaged, 36/36 reference-urgent inputs flagged P1/P2, 25/25 vignettes consistent across languages). That figure is **not blind** for the two fixed vignettes. The blind 61/75 remains the result to quote. All 9 inputs still rated lower than the reference fall under the disputed labels of §6.4.

**SNOMED CT subset verified against the release.** `scripts/snomed_sync.py` looks up every concept in the 2026-07-01 International Edition through a FHIR terminology server (`CodeSystem/$lookup` [26]) and stores each concept's IS-A ancestors (`ValueSet/$expand` with the constraint `>> sctid` [27]). The first run found seven problems that the check digit could not catch. One code was inactive (Otalgia 16001004, replaced by Pain of ear 301354004). Two codes named a different concept: 50582007 is *Hemiplegia*, not hemiparesis (now 20022000), and 280816001 is *Facial palsy*, not facial weakness (now 95666008 |Weakness of face muscles|). Four names differed from the release wording. All seven are fixed. The app now refuses to start if a concept's name differs from the release, and `make snomed-check` repeats the comparison.

**Rules use the hierarchy.** A rule can name a SNOMED CT concept with the standard constraint syntax, for example `<< 131148009 |Bleeding|` (that concept and every descendant). The constraint is expanded through the stored hierarchy when the rules load. The shock rule now reads "any kind of bleeding, plus melena, with dizziness, fainting or altered consciousness". It therefore also covers coughing up blood, which the release files under *Bleeding*. No hand-written list had included it. (In r7 the constraint moved to a P1 rule for bleeding with fainting or confusion and a P2 rule for bleeding with dizziness, because it had come to cover a nosebleed too: §6.14.)

**Thresholds tuned by a script; HuggingFace on ONNX.** `scripts/tune.py` sweeps each backend's similarity threshold on development data only: the level corpus, the no-findings messages and 55 fuzzy-layer probes. The probes are 34 misspellings and paraphrases the lexicon misses, and 21 look-alikes. It picks the best threshold and writes `docs/tuning.md`, and a test keeps the configured defaults inside the tuned range. For char trigrams the threshold moved from 0.60 to 0.62, which removes one false match: Armenian «հազիվ» ("barely") read as cough. The MiniLM backend now runs as the model's official int8 ONNX export: 118 MB, no PyTorch, start-up under a second. Its embeddings differ slightly from the PyTorch model's (cosine 0.97–0.996), so its threshold was re-tuned from 0.93 to 0.96. At 0.93 it caused 2 development regressions and 11 false findings. At its tuned threshold MiniLM recovers 4 of the 34 probes, against 19 for char trigrams; only one of its four ("tooth ake") is one the char trigrams miss. On held-out data it now agrees on 62/75, with one false alarm on a mild rash. Production therefore keeps the char-trigram fallback. (The third review re-tuned both by the same script: 0.64 and 0.97, §6.14.) A Docker build argument (`SEMANTIC_BACKEND=transformer`) produces an image with the model inside, and CI builds that image and checks it offline.

### 6.10 External benchmark: 45 published vignettes

The held-out set is small and was written by the authors. To test on cases that nobody in the project wrote, Shtap was run **once** on the 45 vignettes of Semigran et al. [4], compiled and labelled by physicians: 15 need emergency care, 15 non-emergency care, 15 self-care. The English is the lay-language wording of Schmieding et al. [28], used verbatim. Russian and Armenian are machine translations made by a separate model instance that had no access to Shtap's code, lexicon or tests; no native speaker has reviewed them yet, so English is the external result proper. The protocol was written into the data file and the file checksum-frozen before the run: the input is the text plus age and sex in the booking form; P1–P2 count as emergency, P3–P4 as non-emergency care and P5 as self-care (Shtap books every patient, so its least urgent booking stands in for self-care). The comparators come from public datasets on the same vignettes: 22 symptom checker apps tested in 2020 [29] and 91 US laypeople [28]. `make external-check` re-downloads the sources and confirms the texts, gold levels and comparator counts; `make benchmark` regenerates `docs/external-benchmark.md`, which lists every vignette.

| | Shtap, English (45) | Shtap, 3 languages (135) | 22 apps, 2020 (796) | 91 laypeople (4,095) |
|---|---:|---:|---:|---:|
| 3-level accuracy | 60% | **59%** (CI 47–72%) | 53% | 61% |
| Emergency cases recognised (P1–P2) | 47% | **53%** (CI 29–76%) | 57% | 67% |
| Non-emergency cases | 87% | 82% | 67% | 68% |
| Self-care cases | 47% | 42% | 35% | 47% |
| Other cases not escalated (specificity) | 97% | 94% | 92% | 90% |

The comparison is indicative: the apps asked their own follow-up questions and the laypeople read the vignette, whereas Shtap reads one message and asks nothing back. With the HuggingFace fallback the figures are 60% and 58%; the keyword baseline reaches 44% overall but recognises 7% of emergencies.

* **Overall** Shtap sits in the range of the apps and the laypeople. It is best of the three on non-emergency cases and rarely raises an alarm without cause.
* **It misses emergencies more often than laypeople do.** Of the 21 emergency inputs it missed, 13 still received a same-day slot with a staff notice (P3), and 8 an ordinary appointment with no alert (P4): a swollen, red, painful leg after a hospital stay (suspected deep-vein thrombosis, all three languages), fever after travel to a malaria area (all three), and an older man's cough with fever (two languages; only 10% of the apps got that one right). The pattern is warning signs that need *context* rather than a symptom word (a recent hospital stay, travel, a child's bloody diarrhoea after a hamburger), which the 64 concepts of subset 2.1 and the rules did not model.
* **Two parsing errors** surfaced. In English, "a woman *with a history of* asthma has shortness of breath" was read as past breathlessness: the history cue reached past the condition into the current symptom. In Russian, a toddler's blocked nose described colloquially as «нос не дышит» ("the nose isn't breathing") was read as not breathing and sent to P1.
* **Over-triage**: a bee sting with a swollen lip and explicitly normal breathing went to P1–P2 in every language, because lip swelling alone fires the angioedema red flag.
* **Across languages** 33/45 vignettes received the same published level in all three, against 25/25 on the authors' held-out set: the authors' own set flattered cross-lingual consistency.

This run is the reported result. The gaps it exposed were fixed afterwards (§6.11).

### 6.11 After the external benchmark: fixes and checks

Every gap in §6.10 was examined; those that were real errors were fixed, each with **new development sentences in our own words** (19 vignettes × 3 languages added to the development corpus, now 70 × 3) and unit tests. No external sentence was used, and the external file is unchanged (checksum test). Two changes were not prompted by the benchmark but found while testing the fixes; both are listed.

* **Knowledge (subset 2.2, rules r5).** Three SNOMED CT concepts added and checked against the release by `scripts/snomed_sync.py`: 10601006 |Pain in lower limb|, 247441003 |Erythema| and 87866006 |Trismus|. Two kinds of risk context are now read from anywhere in the message, not only next to the symptom: a recent hospital stay, operation, bed rest or long flight, and any mention of malaria (unless negated right next to it). Eight rules use them: a swollen leg with pain or redness (P3), the same after hospital or surgery (P2, NICE NG158 [31]), red skin with fever (P3, NG141 [32]), fever with possible malaria exposure (P2 [33]), cough with fever at 65 or over (P3, CRB-65 in CG191 [34]), back pain with numbness (P3, NG59 [35]), bloody diarrhoea in a child (P2, CG84 [19]) and trismus (P2).
* **Negation (lexicon 2.3).** A cue that ends a clause now negates a list joined by "or" / «или» / «կամ» before it ("abdominal pain or fever: none", «Փորացավ կամ ջերմություն չունի»). Russian «и» counts only when the earlier noun is not nominative, so «Боли в животе и температуры нет» negates both while «боль в груди и температуры нет» keeps the chest pain. A negation opening a comma list that ends with "or" covers the list ("does not have fever, chills, nausea or vomiting"). Filler words ("has now", «у неё», «արդեն») and a relative clause («Температура, которая была вначале, прошла») no longer block a cue, and "gone away" / «спала» count as resolved. Armenian «առանց» ("without") negates only the next word, so «առանց արյան լուծ» ("diarrhoea without blood") keeps the diarrhoea. In English the main verb now ends a "history of" phrase ("a woman with a history of asthma | has shortness of breath").
* **Phrasings.** Lockjaw, «скованность в шее», «чувствительность к свету», "light-sensitivity", «заболела поясница», «откашливает мокроту», loss of sensation in all three languages, bloody diarrhoea and blood spots on a stool or nappy, and redness of the skin. «нос (заложен,) не дышит» is now a blocked nose; the pattern accepts only a fixed set of words between "nose" and "not breathing", so «кровь из носа, ребёнок не дышит» is still a respiratory arrest (a development test checks it).
* **False matches.** «թմրանյութեր» (drugs) read as numbness; «արյան բծեր» (blood spots) read as a rash; «водянистые выделения» (watery discharge) fuzzy-matched spotting; Armenian «կղանք» (stool) alone fuzzy-matched black stool, because the two-letter word «սև» (black) is ignored by the alignment check (the exemplar now carries a longer distinguishing word). Two look-alike probes were added to the tuning set; the tuned thresholds did not move (0.62 and 0.96).
* **Found while testing.** "Non-bloody diarrhea and vomiting" was read as vomiting blood: "bloody" inside "non-bloody" matched. Fixed for all blood patterns.

**Checks.** Held-out: unchanged at 63/75. Development: 210/210. Adversarial regression set: 42/42. Romanized: unchanged. Backend tests: 970 passing. External, re-run on the current code (**not blind**: the fixes were chosen after seeing these failures, so the gain is optimistic):

| Same 45 vignettes, 135 inputs | Blind run (§6.10) | Current code, not blind |
|---|---:|---:|
| 3-level accuracy | **59%** (CI 47–72%) | 76% (CI 62–87%) |
| Emergency cases recognised (P1–P2) | **53%** | 80% |
| Emergencies booked with no human alerted | 8/45 | 0/45 |
| Same published level in all three languages | 33/45 | 45/45 |

**Deliberately unchanged.** Six disagreements remain, each a judgement rather than a reading error:

* Renal colic stays P3 (same-day). That matches our own held-out label; severe pain is managed the same day, not by ambulance.
* An older man's chest infection stays P3. CRB-65 is 1 (age only), the band for considering hospital assessment, not an emergency; only 10% of the apps chose "emergency" for this case.
* A child with fever, joint pain and a rash stays P3: without "the rash does not fade under a glass", fever with a rash is a same-day case, not a meningococcal alarm.
* A swollen lip after a bee sting stays P2 even with normal breathing. Lip swelling can be the start of anaphylaxis, so a clinician calls back.
* Self-care cases with symptoms stay P4, because Shtap books every patient.
* Two weeks of blocked nose with facial pain stays P5, a routine appointment, which the mapping counts as self-care.

The blind run remains the result to quote. A fresh external set is needed to show whether the fixes generalise.

### 6.12 Second adversarial review: inputs a clinician might type

Before the defence we typed 75 inputs a clinician on the jury might try (58 emergencies across the three languages, 16 routine or harmless messages and one mixed-language message), each with the lowest or highest level we would accept. 59 passed. The 16 that did not:

* **Too low, with a confident answer.** "I can't feel my legs after falling off a ladder" got P4 in all three languages: "falling off" was not read as a fall, and in Russian the «не» of «не чувствую ног» negated «падения» four words later. "Sudden loss of vision in one eye" got P3. Armenian «Դեմքս ծռվել է, խոսել չեմ կարողանում» got P2 where the Russian got P1, because «խոսել չեմ կարողանում» was known only in the other word order. A drowsy patient with diabetes got P3.
* **Not recognised, held for a nurse.** "I took 30 paracetamol tablets an hour ago" (a number of tablets was not an overdose phrasing), "sudden severe pain in my testicle", "a nosebleed that won't stop for an hour", "got an electric shock from a socket", and a snake bite in English and Russian. No concept covered them. These requests were not booked (unclear requests go to nurse review), but the patient was told the urgency could not be assessed.
* **Too high.** "My father died of a heart attack, I want a cholesterol test" and "my mother had a stroke, I want to know my risk" got P2 and alerted staff. Shtap read negation and time but not *who* had the condition, the third property of ConText [9].
* **Deliberate.** "I can't breathe" stays P2 in English and Armenian, as the first review set it (§6.8).

Follow-up probes in the same style found more of the same kind: "heat stroke" read as a stroke, "can't keep anything down" fuzzy-matched to *can't sleep*, and nothing recognised for broken waters, labour contractions, reduced fetal movements or sexual assault.

**Fixes (SNOMED CT subset 2.3, lexicon 2.5.0, rules r6).**

* **Ten concepts**, each verified as active, with the release's name, against the 2026-07-01 International Edition by `scripts/snomed_sync.py` and placed in the IS-A hierarchy: 1845001 |Paraparesis|, 63901009 |Pain in testicle|, 249366005 |Bleeding from nose|, 283840005 |Snake bite - wound|, 371708003 |Injury caused by electrical exposure|, 52072009 |Heat stroke|, 276369006 |Reduced fetal movement|, 169734005 |Spontaneous rupture of membranes|, 247412007 |Labor pain| and 1384209006 |Victim of sexual assault|, with Armenian, Russian and English phrasings.
* **Thirteen rules**, each with its rationale: weakness of both legs (P2, NICE NG59 red flags [35]), numbness or weakness after an injury (P2, NICE NG41 [36]), sudden visual loss (P2, the "Eyes" of BE-FAST [13]), drowsiness or confusion with diabetes (P2), sudden testicular pain (P2, possible torsion), a nosebleed that does not stop (P3), snake bite (P2: Armenia has venomous vipers [39]), electric shock (P3), heat stroke (P2), reduced fetal movements, broken waters and labour (P2: a maternity unit, not a clinic slot [37, 38]), and sexual assault (P2: emergency contraception and HIV prophylaxis work only within 72 hours).
* **Family history**, ConText's *experiencer* [9]. "Family history", "runs in the family" and their Russian and Armenian equivalents make a clause history. A relative's past illness ("my father died of", «у отца был», «մայրս … տարել է») does the same, but only for the diagnoses people name (heart attack, stroke): "my husband had a seizure" stays current, because people book for their family. A present-time cue still wins, now including "an hour ago", «час назад» and «մեկ ժամ առաջ», so "my mother had a stroke an hour ago" stays P2.
* **Negation scope.** A negation word inside another finding's phrase («не» in «не чувствую ног», "not" in "not breathing") no longer negates a neighbouring finding.
* **Phrasings.** "Falling off" and "fallen from"; a fall down the stairs as a dangerous mechanism (NICE head-injury guidance [18]; Russian «лестница» and Armenian «սանդուղք» already meant both stairs and ladder); ten or more tablets in all three languages; "all my mother's tablets"; the second Armenian word order for "cannot speak"; Armenian «ոտքերս չեմ զգում» ("I can't feel my legs"); animal bites; "can't keep anything down".

**Checks.** All 75 inputs now meet the expected level (the two "I can't breathe" inputs at their deliberate P2). Each failure, written in all three languages, and look-alikes that must stay as they are (two ibuprofen tablets, a routine 20-week scan, a spouse's seizure, a relative's stroke an hour ago) are 23 new vignettes in `tests/data/adversarial_cases.yaml`, now 37 × 3 = 111 inputs, all agreeing and consistent across languages. Held-out: unchanged at 63/75 (the blind 61/75 remains the result). Development: unchanged. External benchmark: unchanged for the default engine (76%, 80% of emergencies, not blind); the optional MiniLM backend gains one input (101/135). Tuned thresholds unchanged (0.62 and 0.96). Backend tests at that point: 1,201.

**What it does not show.** The authors wrote these inputs and chose the fixes after seeing the failures, so 75/75 is fit, not generalisation. Comorbidities are read from the form's patient details only: "diabetic" typed in the message is not used. A bare "my mother had a stroke", with no time, is now read as family history; with no current finding the request is held for a nurse, not booked.

### 6.13 Comparison with a general-purpose LLM (ChatGPT)

To answer "couldn't ChatGPT just do this?" with numbers, the same messages were given to plain ChatGPT (web app, Plus account, 11 December 2026, default model, temporary and unpersonalised chats) with the same five levels and waiting times, and to Shtap one message at a time ([llm-comparison.md](llm-comparison.md), regenerated by `scripts/llm_comparison.py` from the saved prompts and answers). There was one chat per corpus and language, so the model never saw two translations of the same case, and each batch was answered twice (the app's *Retry*). Shtap's figures here are not blind: errors found on these corpora had already been fixed.

| | Shtap | ChatGPT run 1 | ChatGPT run 2 |
|---|---:|---:|---:|
| External (physicians' labels): 3-level accuracy, 135 inputs | 102 (76%) | 109 (81%) | 108 (80%) |
| … emergencies recognised (P1–P2), 45 inputs | 36 (80%) | 42 (93%) | 39 (87%) |
| … same published level in all three languages, 45 vignettes | 45 | 41 | 41 |
| Held-out (authors' labels): exact level, 75 inputs | 63 (84%) | 42 (56%) | 45 (60%) |
| … urgent cases kept at P1–P2, 36 inputs | 36 | 36 | 36 |
| Same input, a different level on the second run (210 inputs) | 0 | 18 | |
| … of which across the urgent line (P2 ↔ P3) | 0 | 6 | |

On the physicians' cases ChatGPT is more accurate and recognises more emergencies; this report does not claim otherwise. On the held-out set most of its disagreements are a more urgent level than the authors chose (P2 → P1, P3 → P2), which shows caution rather than error, since those labels are the authors' own. The differences that matter for a booking system lie elsewhere. ChatGPT changed its answer to identical input 18 times in 210, six of them across the line between intercepting a booking and booking it, including emergencies moved below that line, and its level for a case sometimes depended on the language. Shtap gave the same answer every time and in every language, shows the words and points behind each level, and runs on the clinic's own server without sending the patient's text to an outside service (§9).

**Limits.** One model, on one date, through the web app, whose exact version is not shown and changes over time; two runs per batch; ChatGPT read 25–45 messages per prompt while Shtap reads one; and the external vignettes have been public since 2015 and may be in the model's training data. The comparison supports a design choice, deterministic rules with the language model kept out of the decision, not a claim that rules are more accurate. A hybrid in which a language model only suggests concepts and the rules still decide is future work (§10).

### 6.14 Third review: classic red flags, typing errors and untested rules

Before the defence a third review read the whole code base: four reviewers worked on separate parts, and the authors re-checked every finding before acting on it. It tried the presentations a clinician on the jury would test first, measured what a single typing error does, and looked for rules that no test exercised.

**Found.**

* **Red flags rated too low.** "My child has a fever and a rash that doesn't fade under a glass": P4, an ordinary appointment with no alert, in all three languages (no concept for a non-blanching rash). "Fever and my neck is *very* stiff": P4 (the word "very" broke the phrase; «шея очень напряжена» and «պարանոցս չեմ կարողանում թեքել» likewise). "Sudden headache, worst ever": P4 (the comma kept "worst" from the headache). A bee sting with a tight throat and wheezing: P3. "I cut my wrist and it won't stop bleeding": P3. "Last week I had chest pain, now it is back and worse": P5 (read as past history).
* **Too high.** "I have a nosebleed and feel a bit dizzy" was sent an ambulance: the shock rule's `<< 131148009 |Bleeding|` (§6.9) also covered the nosebleed concept added in r6.
* **Inconsistent.** Blue lips were recognised in Russian but not in Armenian («Շուրթերս կապույտ են»), and "my baby is blue" not at all; "I lost consciousness" was P1 but "I passed out" P3.
* **Typing errors.** Swapping the two middle letters of the longest word of each held-out input lowered urgency on 22 of 75, 16 of them from P1–P2 ("bledeing very heavily": P1 → P5).
* **Untested rules.** 13 of the 85 rules never fired on any of the 531 corpus inputs (development, adversarial, held-out and external), and 12 of them were named in no test.
* **Statistics.** The evaluation printed a degenerate interval ("36/36, 95% CI 100–100%") and did not headline exact-P1 sensitivity.

**The held-out set shaped the lexicon more than §5.1 first said.** Its file was added in the same commit as the v2 lexicon (`5fd5972`), and the earlier history was squashed, so git cannot show it was frozen first. In that commit, 16 new patterns match held-out wording that no development sentence contained (for example «торчит кость», "my inhaler isn't helping", "going down to the groin", "won't stop"); removing them changes 7 held-out results. The held-out figures are therefore fit to wording the authors had seen, and the v1 → v2 gain is more optimistic than first stated. The blind external benchmark (59%, §6.10) is the figure for generalisation. All 9 held-out inputs still rated lower than the reference fall on labels discussed after the errors were seen (§6.4), which is one more reason for an independent rater. The numbers were never altered, but the text under-stated this; §5.1 and §8 are corrected.

**Fixes (SNOMED CT subset 2.4, lexicon 2.6.0, rules r7).**

* **Two concepts**, verified against the release by `scripts/snomed_sync.py`: 400991008 |Non-blanching rash| (with fever P1, alone P2, NICE NG240 [56]; the glass test, petechiae, purpura and purple spots in three languages) and 276853009 |Self inflicted injury| (P2, NICE NG225 [57]; with bleeding that will not stop, P1).
* **Three modifiers.** *Worst ever* attaches across the sentence ("the worst headache of my life", "never had a headache like this", «самая сильная в жизни», «կյանքումս ամենաուժեղը») and fires a P2 subarachnoid-haemorrhage rule [58]. *Uncontrolled* ("won't stop", «не останавливается», «չի դադարում») makes bleeding P2. *Allergen exposure* (a sting, peanuts, an injection, "an allergic reaction") applies to the whole message, and breathing difficulty or collapse after it is P1, WAO 2020 criterion 2 [20].
* **Rules corrected.** The WAO criterion-1 rule had counted a rash as the second criterion; it no longer does. Bleeding with fainting or confusion stays P1 through `<< Bleeding`; bleeding with dizziness is now P2, unless the bleeding is heavy, will not stop, or is gastrointestinal (Glasgow-Blatchford [15]), which stay P1.
* **Phrasings.** "Very stiff" and other intensifiers, "can't touch my chin to my chest", "my throat feels tight", «горло сжимает», Armenian blue lips, "my baby is blue", "I'm suffocating" as severe breathlessness, "seizing". "Now it is back" in a later clause makes a symptom from an earlier past-tense clause current again. A patient who writes "I lost consciousness" has come round, so a first-person report is read as a faint; "he lost consciousness" stays *unconscious* (safety bias).
* **A typo layer** (`app/nlp/spelling.py`). A word nothing reads is corrected by one swap of neighbouring letters, or one missing or extra letter, towards a stem of the lexicon's own patterns: the edits that most typing errors are [59]. It is conservative because a wrong correction invents a symptom. A single wrong letter is not corrected ("fewer" never becomes "fever"), the first letter must match, short stems allow only swaps, and a correction is kept only if some pattern then reads the word that did not read it before. Corrected words are shown as approximate in the patient's text, and the layer leaves every clean development sentence unchanged.
* **Every rule has a test.** `tests/test_rule_coverage.py` gives each of the 96 rules an input that must fire it, and fails if a rule is added without one. Writing them found "he has been seizing" unrecognised.
* **Evaluation.** An exact Clopper–Pearson interval when every bootstrap resample is identical [60] (urgent sensitivity 36/36: 73.5–100%), exact-P1 sensitivity in the headline (12/15), and a typo-robustness section.

One fix was shaped by the external set and is disclosed. The exposure rule first counted any facial swelling, which moved the external case "bee sting, swollen lip, breathing fine" from P2 to P1. It was restricted to breathing problems and collapse, because WAO criterion 2 needs laryngeal involvement and the swelling concept cannot tell it from a swollen lip; that case is back at P2, still over-triaged against its self-care label.

**Checks.** Each failure, in all three languages, plus look-alikes that must stay low (a cat allergy, an itchy rash, a cut hand without self-harm) are 15 new vignettes in `tests/data/adversarial_cases.yaml`, now 52 × 3 = 156 inputs, all agreeing.

| | Before this review | After |
|---|---:|---:|
| Held-out (not blind) | 63/75 | 63/75 |
| External, default engine (not blind) | 76%, 80% of emergencies | unchanged |
| One typo per input, held-out: urgency lowered | 22/75 (16 from P1–P2) | 2/75 (none from P1–P2) |
| One typo per input, development: urgency lowered | 46/213 | 1/213 |
| Rules that no corpus input fires and no test names | 12 | 0 |

The fuzzy-match thresholds were re-tuned on development data only by the same script: char trigrams 0.62 → 0.64 (0.62–0.66 tie, its midpoint) and MiniLM 0.96 → 0.97; neither changes a held-out result. Backend tests: 1,487 (coverage 96.5%); frontend 77; browser 106.

**What it does not show.** The fixes were chosen after seeing these failures. The typo figures on held-out inputs measure a layer designed on development data, but they are not blind. Typos in very short stems (Armenian «փսխ», three letters) are not corrected. The char-trigram fallback still matches some look-alikes ("painting" for *fainting*); such results go to a nurse, because an urgent level that rests on a fuzzy match is never booked automatically (§3).

### 6.15 Fourth review: emergencies in a clinician's wording

Clinicians on a jury tend to type the emergencies they know, in their own words. After the third review, 74 new messages were written that way: classic emergencies in wording no corpus contained ("he had a fit", "tearing pain between my shoulder blades", "my baby has been vomiting green", «сыпь, которая не проходит при нажатии», «ցան, սեղմելիս չի անցնում»), in the three languages and in Latin letters, plus ordinary messages that must stay low. Each got a range of acceptable levels (MTS / ESI reasoning) before the first run.

**Found** (lexicon 2.6, rules r7): 15 of the 74 fell outside their range.

* **5 emergencies booked with no alert (P4).** A fever with a rash that does not fade when pressed, in Russian and Armenian wording the lexicon lacked (one Russian, two Armenian); "my baby has been vomiting green"; "sudden tearing pain between my shoulder blades" at 65.
* **2 only fast-tracked (P3).** "He collapsed and isn't responding" ("isn't" was not read like "not"); "I can't swallow my own spit and my voice is muffled".
* **1 intercepted one level low (P2).** "She had a seizure lasting 10 minutes and still isn't waking up".
* **5 held for a nurse**, because nothing was recognised: "he had a fit", "my wrist looks bent the wrong way", "I can't pee and my belly is hard". The safety net worked, but the words should be read.
* **2 over-triaged (P3):** "the cut has stopped bleeding".

While fixing these, one false alarm turned up: "fever not responding to paracetamol" was **P1**, read as an unresponsive patient. The fuzzy layer did the same with "unresponsive" and «не реагирует» once the lexicon was corrected.

**Fixes (SNOMED CT subset 2.5, lexicon 2.7.0, rules r8).**

* **One concept,** verified against the release: 267064002 |Retention of urine| (P3 [62]).
* **Four modifiers and six rules.** *Tearing* chest, back or abdominal pain is P2, the high-risk pain feature of the aortic dissection detection risk score [61]. *Bilious* (green) vomit is P2 under 5 years (NICE CG84 [19]) and P3 at any age. A sore throat with *airway compromise* (drooling, cannot swallow saliva, a muffled voice, stridor) is P2 [63]. A limb that looks *deformed* after an injury is P3 (MTS limb problems).
* **Phrasings.** "Isn't responding", "isn't waking up", "hasn't come round"; "had a fit" (but not "a fit of coughing"); pain between the shoulder blades; "I fell", "I tripped", "a cut on my finger", «порез», «կտրվածք». A rash that does not fade *when pressed* («не проходит при нажатии», «սեղմելիս չի անցնում»); a rash that "has not gone for a week" stays an ordinary rash.
* **"Responding to"** counts as unresponsiveness only when a person or a stimulus follows ("not responding to me", "to his name", "to pain"), not a medicine.
* **Bleeding that has stopped** is not current bleeding: "the cut has stopped bleeding", «кровотечение остановилось», «արյունահոսությունը դադարեց». "It hasn't stopped bleeding" still is, and still makes it P2. As a consequence, "the bleeding stopped but now I feel dizzy" is scored on the dizziness alone (P4); this is a deliberate choice.
* **The fuzzy layer no longer overrules the lexicon.** If the lexicon reads the very words of a fuzzy match as that concept on their own, it saw them in the message and rejected them there through their context, so the fuzzy match is dropped (`SymptomExtractor._lexicon_reads`). The typo layer already worked this way. It changed none of the 34 development probes.

**Checks.** The 74 messages, 18 look-alikes that must not match ("I had a fit of laughter", "fever not responding to paracetamol", "my eyes are tearing and I have back pain") and 10 that must still be read ("it hasn't stopped bleeding") are `tests/data/clinical_probe_cases.yaml`, 102 cases, all passing. A further test requires every probe whose range is P1–P2 to be intercepted. Every new rule has a trigger in `tests/test_rule_coverage.py`, and a new test requires every modifier to have a patient-facing label in all three languages.

| | Before this review | After |
|---|---:|---:|
| Clinical probe, 74 messages: outside the acceptable range | 15 | 0 |
| …of which emergencies booked with no alert | 5 | 0 |
| Held-out, default engine (not blind) | 63/75 | 63/75 |
| External, default engine (not blind) | 102/135 (76%), 80% of emergencies | unchanged |
| Development and adversarial corpora | 213/213, 156/156 | unchanged |

The thresholds were re-tuned on development data only. Char trigrams stayed at 0.64. MiniLM moved to 0.96 at this stage and back to 0.97 after §6.16, so its held-out (63/75) and external (102/135) results are where they were. Production keeps the char-trigram fallback. Backend tests: 1,626 (coverage 96.5%); frontend 79; browser 106.

**What it does not show.** The probe was written for this project and its failures were fixed against it, so 0 of 74 is fit, not generalisation; the 15 of 74 of the first run is the honest figure. No clinician has reviewed the acceptable levels. `docs/clinician-review/` holds a blind rating sheet in the three languages, for the 25 held-out vignettes and the red-flag rules, and a script that computes a physician's agreement with the authors' labels and with Shtap (weighted κ, under-triage listed). It has not been completed by a physician yet.
### 6.16 Real patients' own words: the RepVig benchmark

Every set so far was written: by the authors, or by physicians for a study. To test on the way people actually describe their symptoms, Shtap was run on the RepVig set [30]: 45 posts in which people asked Reddit's r/AskDocs about their own symptoms in June 2023, sampled to represent what people ask, each given a triage level by two licensed physicians independently and agreed by discussion. Nobody in this project wrote or labelled them. The posts belong to their authors, so the repository stores only each post's link, its level and a SHA-256 of its text; `python -m scripts.repvig fetch` downloads the June 2023 Internet Archive copy, from the same weeks the physicians read it, and refuses a text whose hash differs. One post (a non-emergency) could not be retrieved from the archive and was dropped before the run, leaving 44. They are English only and are not translated, since the texts are not ours to redistribute.

**Protocol**, fixed in `tests/data/external_repvig45.yaml` before the first run: the input is the post's title and body as written; age and sex go in the booking form when the post states them in the usual "28F" form; P1–P2 count as emergency, P3–P4 as non-emergency care, P5 as self-care; the physicians' "1-day urgent" counts as non-emergency, as in the paper. The gold levels are 2 emergency, 29 non-emergency and 13 self-care, so this set says much about over-triage and little about missed emergencies.

| On the 44 posts | Accuracy | Emergency | Non-emergency | Self-care |
|---|---:|---:|---:|---:|
| **Shtap, blind run** | **18/44 (41%)**, 95% CI 26–57% | 2/2 | 12/29 | 4/13 |
| Shtap after the fixes below (not blind) | 25/44 (57%), CI 41–72% | 2/2 | 20/29 | 3/13 |
| Laypeople, 198 (paper) | 62% | 79% | 73% | 35% |
| 12 symptom-checker apps (paper) | 68% | 75% | 76% | 47% |
| 5 LLMs incl. GPT-4 (paper) | 68% | 50% | 95% | 6% |

The comparators are the paper's own figures on the same posts; their accuracy is a mean over participants, apps or models. **On real patients' words, Shtap was well below laypeople, apps and LLMs.** It intercepted both emergencies, and its errors went both ways (11 more urgent than the physicians, 15 less urgent).

**Why.** Real posts are long, informal and anxious (median 133 words), and the lexicon had been built on short messages.
* **Things it did not know**: a lump or a "strange mass", "no period in 4 months", irregular periods, "diahrea", "a weird drop in my heart rhythm", "my lungs hurt", a dog's tooth scraping the skin. Five posts had no recognised symptom at all; those requests go to a nurse rather than being booked, but the mapping scores them as self-care.
* **Things it misread**, all of them over-triage: the typo layer turned "tried" into "tired" (fatigue) in three posts; "this has me very confused" was read as confusion; "the left side of my lip is numb" as weakness of one side of the body (a stroke rule, P2); the fuzzy layer read "it's not anything chronic" as "not breathing" (P1) and "rough" as cough.
* **Ambiguity rules cannot resolve**: one poster wrote "I got an electric shock… I got stabbed" to describe a sensation, and another worried their family would find them "dead on the floor from choking"; both stayed P1.

**Fixes (SNOMED CT subset 2.6, lexicon 2.8.0, rules r9).** Three verified concepts, 300848003 |Mass of body structure|, 14302001 |Amenorrhea| and 80182007 |Irregular periods|, each a standard booking (P4), as NHS advice is to see a GP. The missing phrasings above, in the three languages where they apply. Puzzlement ("has me confused", "I'm confused about why", "it's confusing") is no longer confusion; one side of the lip, face or chest is no longer one side of the body; a simile ("feels like I'm being stabbed", "electric shocks in my neck", "like an electric shock") is no longer an injury. Pronouns ("anything", "nothing") and common look-alikes ("rough", "though") became fuzzy-layer stopwords. **The typo layer now never corrects a real English word**: `scripts/spelling_protected.py` runs every word of a public-domain dictionary through it and lists the 100 that would otherwise become a finding ("tried", "grasping" → gasping, "scaled" → scald, "sizing" → seizing, "stoke" → stroke). Russian and Armenian have no such list yet.

**Checks.** `tests/test_real_wording.py` tests each fix on short sentences of the same kind, with the look-alikes that must stay unmatched ("my baby bump", "I bumped my head", "period pain"), since the posts themselves cannot be stored. `tests/test_repvig.py` guards the frozen file and, where the posts have been fetched, that both emergencies stay intercepted. The held-out (63/75), external (102/135), development (213/213), adversarial (156/156) and clinical-probe results did not change. MiniLM's tuned threshold went back to 0.97 (§6.15). Backend tests: 1,681 (coverage 96.5%).

**What it does not show.** The fixes were chosen after seeing these failures, so 57% is fit; the blind 41% is the result. 44 posts give wide intervals, two emergencies say almost nothing about missed emergencies, and the posts are raw where the paper's participants saw them with typos corrected. Still, it is the clearest evidence in this report of what the system does with what real people write, and it shows where the work is: a lexicon covers phrasings someone thought of, and real people keep finding others.

---

## 7. Reliability of the workflow

Classification is only useful if the action it triggers happens. Five properties support that, each covered by an automated test:

1. **No lost alerts.** An intercepted booking, its alert and their audit entries are written in **one database transaction**. The alert is queued for dispatch only after that commit. If the process stops before the commit, nothing is stored. If it stops after, start-up recovery re-queues the stored alert. An earlier version wrote these separately, and a review of the documentation found the gap: a crash in between could leave a booking that told the patient staff had been alerted, with no alert. It is now fixed and tested.
2. **Escalation.** An alert not acknowledged before its deadline (a configurable demo setting) moves to the next rank of the on-call chain. An alert raised while nobody is on duty is delivered when someone starts a shift.
3. **Concurrency safety.** Every alert change is version-checked (optimistic locking), so an acknowledgement can never be overwritten by a dispatch that started earlier.
4. **A closed loop.** Closed-loop communication means a result is sent, received, acknowledged *and acted upon* [53]. Acknowledging only stops escalation; the clinician then logs each unanswered call and records the outcome in the categories of the NHS Wales 111 final outcomes [54]: sent to emergency care, seen or booked today, appointment booked, advice given, could not reach the patient, or other. A request is never closed silently: *could not reach* needs three logged calls, as in NHS 111 and GP call-back practice, and for an urgent request a note on what was done next; *other* needs a note; a tick records safety-net advice. The patient's tracker then says the request was dealt with, with the same safety-net advice, but never the outcome. Response times per priority (median and 90th percentile to acknowledge, to first contact and to resolve, measured from when the alert was raised) let a clinic check itself against its targets.
5. **Reaching staff away from the dashboard.** Alerts that nobody sees are alarms in name only, and alarm fatigue is the commonest contributing factor in alarm-related harm [55]. Critical and high alerts can sound and raise a system notification on a clinician's device, and the assigned clinician can be paged on Telegram, whose bot interface is free and needs no business verification. Each clinician connects their own Telegram from the dashboard: a one-time code (random, single use, valid for 10 minutes, stored only as a hash) opens the clinic's bot, and one press of *Start* links the chat to that account; no administrator has to collect chat identifiers. Normal alerts stay on the dashboard. A notification or page carries the priority and a link only, never the patient's name, words or findings (§9), and acknowledging stays on the signed-in dashboard. Because the bot token is part of every Telegram request URL, the HTTP client's request logging is switched off and a log filter masks anything shaped like a token; a test shows that without these the token would be logged.

A real clinic adds its own clinicians and administrators with a command-line tool (production mode refuses the demo accounts); deactivating someone who leaves ends their shift, so no alert is routed to them.

---

## 8. Limitations and threats to validity

* **Author-assigned labels and corpora.** The development and held-out corpora and their reference levels were written by the two authors, and no independent rater or clinician reviewed them; those results are agreement with the authors' labels. The external benchmark (§6.10) is the one exception: physicians' labels on published vignettes, but only 45 of them, with Russian and Armenian machine-translated and not yet reviewed by native speakers. Clinician labelling of real messages, with inter-rater agreement, is the necessary next step.
* **Missed emergencies on external cases.** In the blind run Shtap recognised 53% of the external emergencies, fewer than laypeople (67%), and 8 of 45 emergency inputs received an ordinary appointment, mostly because context (a recent hospital stay, travel to a malaria area) was not modelled. The fixes (§6.11) raise this to 80% with no emergency booked unalerted, but on the same vignettes that revealed the gaps: that figure is not evidence of generalisation.
* **The held-out set shaped the lexicon.** Its sentences never fed the tuned thresholds, but v1's failures on it decided which phenomena the development corpus covers, and 16 patterns written with it match its wording directly (§5.1, §6.14). The held-out figures, including the blind 61/75, are therefore fit to wording the authors had seen, and the v1 → v2 gain is optimistic. Two held-out errors were also fixed after they were seen (§6.9). The blind external benchmark (§6.10) is the figure for generalisation; a held-out set written by people outside the project, frozen in a dated commit before any change, would settle it.
* **Coverage keeps being found incomplete.** Each round of adversarial testing found gaps the corpora had not (§6.8, §6.10, §6.12). Each was fixed, but the next round is likely to find more; only cases written by people outside the project can measure how much is still missing.
* **Small held-out set.** With 25 vignettes the intervals are wide (≈ ±14 points), and differences of one or two inputs between systems are within noise.
* **Real patients' words.** On 44 posts in which real people described their symptoms, the blind run agreed with physicians on 41%, well below laypeople (62%), symptom-checker apps (68%) and LLMs (68%); 57% after fixes, not blind (§6.16). The lexicon was built on short written messages, and real posts keep showing phrasings it lacks.
* **Written vignettes, not real messages.** Real messages are longer and noisier. One typing error is now handled (§6.14), but two errors in one word, or a wrong letter, are not. Romanized input is handled, but it was measured only on a development set written by the authors (§6.6), and real romanization varies more.
* **Design choices, not clinical standards.** The score thresholds, weights, routing table and acknowledgement deadlines are the project's own and are demo settings. Only the fuzzy-match thresholds are tuned by a procedure, and only on development data.
* **A SNOMED CT subset, not the full terminology.** The 83 concepts and their hierarchy are checked against the International Edition, but the lexicon only knows these concepts. A symptom outside them is not recognised; the request is held for a nurse, not guessed.
* **The recorded outcome is the clinician's report.** Shtap is not connected to a telephone system or a medical record, so it cannot confirm that a call happened or that a patient was seen. Notifications reach an open browser; push to a locked phone is future work.
* **Regulatory status.** Software that influences care decisions would be regulated as a medical device; this prototype has not been through any conformity assessment. §9 sets out the classes and rules it would likely fall under.

---

## 9. Regulatory and ethical considerations

Shtap is a research prototype, labelled as such on every page, and it holds no real patient data. A version deployed in a clinic would meet four sets of rules.

**Medical-device law.** Software whose output is used to take decisions about diagnosis or treatment is a medical device under the EU Medical Device Regulation. Its Rule 11 places such software in class IIa, in class IIb where a wrong decision could cause a serious deterioration of health, and in class III where it could cause death or an irreversible deterioration [45, 46]. Triage that can delay an emergency would be at least class IIb. Armenia, as a member of the Eurasian Economic Union, follows the Union's classification rules, which since 2023 have a section on software [49]. Software that uses artificial intelligence, defined there as finding solutions "without a predetermined algorithm", is class 3; other software is classified by a table of use conditions and type of information. Shtap's rules are a predetermined algorithm, so the table would apply. Software for emergency care is category A, which gives class 2b if its output needs a clinician's confirmation and class 3 if it calls for immediate action by itself. The same rules allow category A software to be used only by trained medical workers. That supports Shtap's division of labour, in which staff make every decision and the patient is told only to call 103 / 112 or to expect a call-back, but it also means the level and explanation shown to patients would have to be reviewed before any real use. The "not a medical device" label describes the prototype, not what a deployed version would be.

**The EU AI Act.** It lists "emergency healthcare patient triage systems" among the high-risk uses in Annex III [47]. After the 2026 amendment those obligations apply from 2 December 2027, and from 2 August 2028 for AI that is part of a regulated medical device [48]. The Act's definition of an AI system excludes systems based on rules defined solely by people (recital 12), which describes Shtap's default engine but not its optional MiniLM backend, a machine-learned model. The Act does not apply in Armenia; it is used here as the most detailed current benchmark.

**Personal data.** Armenia's Law on Protection of Personal Data treats health data as a special category: processing it needs the person's consent unless a law provides otherwise, and the Personal Data Protection Agency must be notified before processing begins [50]. A deployment would need explicit consent on the booking form and that notification. The design already limits what is exposed: logs and webhooks carry identifiers, codes and levels but no free text, and a request's reference shows its stage but no personal details (technical guide §12). Sending patients' messages to an external LLM service, as §6.13 did with written vignettes, would pass special-category data to a third party, one more reason to keep the decision on the clinic's server.

**Terminology licence.** The concept identifiers and English names of the SNOMED CT International Edition can now be used free of charge under SNOMED International's Global Patient Set, expanded in March 2026 [52]. The stored IS-A relationships are not part of it, so the repository keeps its SNOMED CT notice, and production use needs a licence (§8).

**Ethics.** Against the six principles of the WHO guidance on AI for health [51]:

* *Protecting autonomy.* Staff decide: the system stops a booking only by handing it to a person (an alert or a nurse review), and a P5 request is still booked.
* *Safety and well-being.* Rules can only raise urgency, ambiguity resolves to over-triage, unclear requests go to a nurse, and adversarial reviews are repeated and kept as regression tests (§6.8, §6.12).
* *Transparency.* Every finding, code and point behind a level is shown, and the knowledge base is public.
* *Accountability.* Every action is in an append-only audit log, and each result records the knowledge versions that produced it.
* *Inclusiveness.* The three languages Armenian patients write in, including Latin-letter typing, with consistency across languages tested.
* *Responsiveness.* Versioned knowledge and a regression suite that every fix extends.

The risks that remain are those of §8: reference labels not yet set by clinicians, coverage that each review finds incomplete, and automation bias, staff trusting a confident level too much, which is why every level comes with its reasons.

---

## 10. Future work

* **Independent labels.** The first step is ready: `docs/clinician-review/` holds a blind rating sheet (Armenian, Russian, English) for the 25 held-out vignettes and the red-flag rules, and `make clinician-score` computes a physician's agreement with the authors' labels and with Shtap (§6.15). A cheap complement: each author re-labels the held-out vignettes independently, and the report gives the inter-rater κ between the two. The real step: clinicians label a new corpus, with inter-rater agreement, before any clinical claim. The same people should write a new held-out set, frozen in a dated commit before anyone changes the engine (§6.14).
* **Real messages.** A new held-out corpus of real (anonymised, consented) booking messages, including romanized ones.
* **Broader coverage.** The adversarial review (§6.8) found gaps that a fixed corpus did not, and they were fixed. The external benchmark (§6.10) found more, now fixed (§6.11). Measuring how well such fixes generalise needs cases the engine has not seen, never the frozen sets. The RepVig posts [30] did this once (§6.16); the next step is a second sample of real posts, drawn the same way and frozen before anyone looks at them. A standing red-team set, extended before every release, would make this routine.
* **Translations.** Native speakers should review the Russian and Armenian external vignettes; a corrected version would be a new file, reported alongside this run.
* **Terminology.** The subset is now verified against the release offline (§6.9). Production needs a SNOMED CT licence and live queries to a licensed terminology server, which would also let the lexicon grow beyond 83 concepts by following the hierarchy.
* **A language model as a second reader.** A multilingual model or LLM that may only send a request to nurse review, never lower a level, would catch phrasings the lexicon misses while the rules keep the decision (§6.13). Its effect would have to be measured on cases neither component was tuned on.
* **Reaching staff.** Web Push through a service worker, so a locked phone is paged too (on iPhone this needs the site installed as an app); acknowledging from the Telegram chat itself, through a webhook verified by its secret token (accounts are already linked through a one-time code); a duty rota instead of each clinician switching their own shift; and the number of interruptions per clinician per shift, to watch for alarm fatigue.
* **Operations.** Alembic schema migrations; Redis or PostgreSQL LISTEN/NOTIFY for the event bus and queue, so that more than one API process can run.

---

## 11. Conclusion

On held-out vignettes, Shtap's priority agreed with author-assigned reference levels on 61 of 75 inputs, and it was consistent across Armenian, Russian and English for 23 of 25 vignettes. On 45 published, physician-labelled vignettes its overall accuracy (59%) was in the range of commercial symptom checkers (53%) and laypeople (61%), but in that blind run it recognised fewer emergencies than either; context-dependent warning signs were the clearest gap. They are now modelled (§6.11), though the improvement is measured on the same vignettes and needs a fresh set to confirm. Errors rarely changed the booking workflow in a dangerous direction. 58 of 75 requests received exactly the booking action their reference level implies. Of 36 reference-urgent inputs, one lost its interception and three kept it with a lower alert priority. Four requests with no recognised current symptom were held for a nurse rather than booked. The one missed interception was a parsing gap; it has since been fixed and disclosed, with the blind result kept as the figure to quote (§6.9). The system's main contribution is the end-to-end workflow: an explainable multilingual classification that reliably changes what happens to a booking and who is alerted, including when no one responds. Against plain ChatGPT on the same cases it was less accurate on the physicians' vignettes but gave the same answer every time and in every language (§6.13), and a second and a third adversarial review found and fixed further gaps, including classic red flags and typing errors (§6.12, §6.14). A fourth, with emergencies written the way a clinician would type them, still found 15 of 74 outside their acceptable level, 5 of them emergencies booked with no alert; they are fixed, but the lesson is that a lexicon has a long tail, which is why every urgent decision stays with staff and a request with nothing recognised goes to a nurse (§6.15). On real patients' posts the blind agreement with physicians was 41%, below laypeople's 62%, which is the most honest single measure in this report of what remains to be done (§6.16). The third review also showed that the authors' held-out set shaped the lexicon, so its figures are fit rather than generalisation; the blind external benchmark is the honest measure of how the system does on cases it has not seen. Its clinical value remains unproven until it is tested against independent clinician labels.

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
10. Reimers N, Gurevych I. Making monolingual sentence embeddings multilingual using knowledge distillation. In: *Proceedings of EMNLP 2020.* ACL; 2020:4512–4525. Model: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (int8 ONNX export `onnx/model_quint8_avx2.onnx`, revision `e8f8c21`).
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
26. HL7 International. *FHIR R4, CodeSystem `$lookup` and ValueSet `$expand` operations*; *Using SNOMED CT with HL7 FHIR.* https://hl7.org/fhir/R4/snomedct.html. Server used: https://tx.fhir.org/r4.
27. SNOMED International. *SNOMED CT Expression Constraint Language: Specification and Guide.* https://confluence.ihtsdotools.org/display/DOCECL
28. Schmieding ML, Mörgeli R, Schmieding MAL, Feufel MA, Balzer F. Benchmarking triage capability of symptom checkers against that of medical laypersons: survey study. *J Med Internet Res* 2021;23(3):e24475. Data: doi:10.5281/zenodo.4454538 (CC BY 4.0).
29. Schmieding ML, Kopka M, Schmidt K, Schulz-Niethammer S, Balzer F, Feufel MA. Triage accuracy of symptom checker apps: 5-year follow-up evaluation. *J Med Internet Res* 2022;24(5):e31810. Data: doi:10.5281/zenodo.6054093 (CC BY 4.0).
30. Kopka M, Napierala H, Privoznik M, Sapunova D, Zhang S, Feufel MA. The RepVig framework for designing use-case specific representative vignettes and evaluating triage accuracy of laypeople and symptom assessment applications. *Sci Rep* 2024. doi:10.1038/s41598-024-83844-z.
31. National Institute for Health and Care Excellence. *Venous thromboembolic diseases: diagnosis, management and thrombophilia testing* (NG158). London: NICE; 2020, updated 2023.
32. National Institute for Health and Care Excellence. *Cellulitis and erysipelas: antimicrobial prescribing* (NG141). London: NICE; 2019.
33. Lalloo DG, Shingadia D, Bell DJ, Beeching NJ, Whitty CJM, Chiodini PL. UK malaria treatment guidelines 2016. *J Infect* 2016;72(6):635–649.
34. National Institute for Health and Care Excellence. *Pneumonia in adults: diagnosis and management* (CG191). London: NICE; 2014, updated 2023.
35. National Institute for Health and Care Excellence. *Low back pain and sciatica in over 16s: assessment and management* (NG59). London: NICE; 2016, updated 2020.
36. National Institute for Health and Care Excellence. *Spinal injury: assessment and initial management* (NG41). London: NICE; 2016.
37. Royal College of Obstetricians and Gynaecologists. *Reduced Fetal Movements* (Green-top Guideline No. 57). London: RCOG; 2011.
38. National Institute for Health and Care Excellence. *Preterm labour and birth* (NG25). London: NICE; 2015, updated 2022.
39. World Health Organization. *Snakebite envenoming: a strategy for prevention and control.* Geneva: WHO; 2019.
40. Williams CYK, Zack T, Miao BY, et al. Use of a large language model to assess clinical acuity of adults in the emergency department. *JAMA Netw Open* 2024;7(5):e248895.
41. Masanneck L, et al. Triage performance across large language models, ChatGPT, and untrained doctors in emergency medicine: comparative study. *J Med Internet Res* 2024;26:e53297.
42. Bean A, et al. Reliability of LLMs as medical assistants for the general public: a randomized preregistered study. *Nat Med* 2026;32(2):609–615.
43. Ramaswamy A, Tyagi A, Hugo H, et al. ChatGPT Health performance in a structured test of triage recommendations. *Nat Med* 2026. doi:10.1038/s41591-026-04297-7.
44. Davidson R, Hardman W, Amit G, et al. SNOMED CT entity linking challenge. *J Am Med Inform Assoc* 2025;32(9):1397–1406.
45. Regulation (EU) 2017/745 of the European Parliament and of the Council of 5 April 2017 on medical devices, Annex VIII, Rule 11.
46. Medical Device Coordination Group. *MDCG 2019-11: Guidance on qualification and classification of software in Regulation (EU) 2017/745 (MDR) and Regulation (EU) 2017/746 (IVDR).* Brussels: European Commission; 2019.
47. Regulation (EU) 2024/1689 of the European Parliament and of the Council of 13 June 2024 laying down harmonised rules on artificial intelligence (Artificial Intelligence Act), recital 12 and Annex III, point 5(d).
48. Regulation (EU) 2026/1744 amending Regulation (EU) 2024/1689 (Digital Omnibus on AI). *Official Journal of the European Union*, 24 July 2026.
49. Eurasian Economic Commission. *Rules for classification of medical devices depending on the potential risk of use* (Decision No. 173 of 22 December 2015), as amended by Decision No. 65 of 23 May 2023, section IV and paragraphs 43–48.
50. Republic of Armenia. Law HO-49-N of 18 May 2015 *On Protection of Personal Data*, as amended.
51. World Health Organization. *Ethics and governance of artificial intelligence for health: WHO guidance.* Geneva: WHO; 2021.
52. SNOMED International. *SNOMED CT Global Patient Set.* London: SNOMED International; expanded 11 March 2026. https://www.snomed.org/gps
53. The Joint Commission. *Advancing safety with closed-loop communication of test results.* Quick Safety, Issue 52. Oakbrook Terrace, IL: The Joint Commission; December 2019.
54. Digital Health and Care Wales. *111 Service Final Outcomes* (Data Standard Change Notice DSCN 2022/53). Cardiff: DHCW; 2022.
55. The Joint Commission. *Medical device alarm safety in hospitals.* Sentinel Event Alert, Issue 50. Oakbrook Terrace, IL: The Joint Commission; 8 April 2013.
56. National Institute for Health and Care Excellence. *Meningitis (bacterial) and meningococcal disease: recognition, diagnosis and management* (NG240). London: NICE; 2024.
57. National Institute for Health and Care Excellence. *Self-harm: assessment, management and preventing recurrence* (NG225). London: NICE; 2022.
58. National Institute for Health and Care Excellence. *Headaches in over 12s: diagnosis and management* (CG150). London: NICE; 2012, updated 2021.
59. Damerau FJ. A technique for computer detection and correction of spelling errors. *Commun ACM* 1964;7(3):171–176.
60. Clopper CJ, Pearson ES. The use of confidence or fiducial limits illustrated in the case of the binomial. *Biometrika* 1934;26(4):404–413.
61. Rogers AM, Hermann LK, Booher AM, et al. Sensitivity of the aortic dissection detection risk score, a novel guideline-based tool for identification of acute aortic dissection at initial presentation: results from the International Registry of Acute Aortic Dissection. *Circulation* 2011;123(20):2213–2218.
62. Selius BA, Subedi R. Urinary retention in adults: diagnosis and initial management. *Am Fam Physician* 2008;77(5):643–650.
63. NHS Greater Glasgow and Clyde. *Acute sore throat* (paediatric clinical guideline). Glasgow: NHS GGC. https://clinicalguidelines.scot.nhs.uk/nhsggc-paediatric-clinical-guidelines/nhsggc-guidelines/emergency-medicine/acute-sore-throat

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
