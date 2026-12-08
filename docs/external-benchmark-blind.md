# External benchmark: 45 published vignettes

_**Frozen copy of the blind run** (2026-12-09; ontology subset 2.1, lexicon 2.2.0, rules 2026.12-r4), saved before any change it prompted. Never regenerated. The live report, with the current code, is [external-benchmark.md](external-benchmark.md)._

**What this measures:** Shtap's triage on 45 case vignettes that **other people wrote and physicians labelled**, the set used since 2015 to audit commercial symptom checkers. None of the cases was written by the project authors, and nothing in the engine was tuned on them. It is still a vignette study, not a clinical validation.

## Protocol (fixed before the first run)

* **Cases:** 45 vignettes from Semigran et al. (BMJ 2015), 15 per gold level (emergency care / non-emergency care / self-care), in the lay-language English wording of Schmieding et al. (JMIR 2021, CC BY 4.0). English is used verbatim.
* **Translations:** Russian and Armenian were machine-translated for this project by a separate Claude instance that had no access to Shtap's code, lexicon or tests (rules: faithful, third person, lay register, Celsius only, local drug names). No native speaker has reviewed them yet; English, used verbatim, is the external result proper.
* **Inputs:** the vignette text, plus the patient's age and sex in the booking form, as every symptom checker asks first. No other form fields. Language is auto-detected.
* **Mapping** of Shtap's five levels to the three published ones: **P1–P2 → emergency** (booking intercepted: ambulance advice or clinician call-back within 10 min); **P3–P4 → non-emergency care** (same-day or standard appointment); **P5 → self-care** (routine booking: Shtap has no "stay at home" outcome, so its least-care outcome stands in).
* **Metrics:** 3-level accuracy; emergency sensitivity (emergency cases at P1–P2) and specificity (other cases at P3–P5), the two-way split Schmieding et al. (2022) use to compare systems; and what the router actually did with the emergencies.
* **Intervals:** 95% cluster bootstrap over vignettes (the three languages of one vignette are not independent), exact Clopper–Pearson on vignettes when every resample is identical.
* **Data file:** `tests/data/external_semigran45.yaml` (version `external-semigran45-2026-12-09`), checksum-guarded by `tests/test_external_benchmark.py`.

## Result

| System | Inputs | 3-level accuracy | 95% CI | Emergency sensitivity | Emergency specificity |
|---|---:|---:|---:|---:|---:|
| Shtap (default engine) | 135 | 80/135 (59.3%) | 47%–72% | 24/45 (53.3%) | 85/90 (94.4%) |
| Shtap + HuggingFace MiniLM fallback | 135 | 81/135 (60.0%) | 48%–72% | 26/45 (57.8%) | 85/90 (94.4%) |
| Keyword baseline | 135 | 60/135 (44.4%) | 32%–57% | 3/45 (6.7%) | 89/90 (98.9%) |

Default engine, 95% CIs: emergency sensitivity 29%–76%; specificity 86%–100%.

## Against published comparators (English vignettes)

| | Shtap, English | Shtap, all three languages | 22 symptom checker apps, 2020 | 91 laypeople |
|---|---:|---:|---:|---:|
| 3-level accuracy | 27/45 (60%) | 80/135 (59%) | 424/796 (53%) | 2492/4095 (61%) |
| … on emergency cases | 7/15 (47%) | 24/45 (53%) | 154/271 (57%) | 921/1365 (67%) |
| … on non-emergency cases | 13/15 (87%) | 37/45 (82%) | 182/270 (67%) | 934/1365 (68%) |
| … on self-care cases | 7/15 (47%) | 19/45 (42%) | 88/255 (35%) | 637/1365 (47%) |
| Emergency sensitivity | 7/15 (47%) | 24/45 (53%) | 154/271 (57%) | 921/1365 (67%) |
| Emergency specificity | 29/30 (97%) | 85/90 (94%) | 484/525 (92%) | 2446/2730 (90%) |

* Apps: 796 evaluations of the same 45 vignettes by 22 apps in 2020 (not every app could take every case); laypeople: 4,095 evaluations, every participant read every vignette. Computed from the public datasets; the counts per vignette are in the data file.
* The comparison is indicative, not like for like: the apps took the case through their own questionnaires and the laypeople read it, while Shtap reads one free-text message and asks nothing back. Semigran et al. (2015) reported 80% / 55% / 33% correct for the 2015 apps on emergency / non-emergency / self-care cases.
* Shtap's self-care column is a lower bound by design: it books every patient who asks for an appointment, so "self-care" can only mean its least urgent booking.

## What happened to the emergency cases

The 45 emergency inputs (15 vignettes × 3 languages), by the router's actual action:

| Router action | Inputs |
|---|---:|
| intercepted, CRITICAL alert (P1) | 12 |
| intercepted, clinician call-back (P2) | 12 |
| held for nurse review before any booking | 0 |
| same-day slot + staff notice (P3) | 13 |
| standard slot (P4) | 8 |
| routine slot (P5) | 0 |

**Emergencies booked as an ordinary appointment with no human alerted: 8/45.**

## By language

| Language | 3-level accuracy | Emergency sensitivity |
|---|---:|---:|
| en | 27/45 (60.0%) | 7/15 (46.7%) |
| ru | 26/45 (57.8%) | 8/15 (53.3%) |
| hy | 27/45 (60.0%) | 9/15 (60.0%) |

* Vignettes given the same published level in all three languages: **33/45**.

## Confusion (default engine, all languages)

| gold \ Shtap | P1 | P2 | P3 | P4 | P5 |
|---|---:|---:|---:|---:|---:|
| Emergency | 12 | 12 | 13 | 8 | 0 |
| Non-emergency | 1 | 0 | 23 | 14 | 7 |
| Self-care | 2 | 2 | 5 | 17 | 19 |

## Every vignette

Level per language (en / ru / hy); ✗ marks a published level that differs from the gold one. "Apps" is the share of the 2020 apps that got the case right.

| # | Case (short) | Gold | en | ru | hy | Apps |
|---:|---|---|---|---|---|---:|
| 1 | confused and drowsy after paracetamol overuse | Emergency | P2 | P2 | P2 | 62% |
| 2 | child: sudden severe stomach pain, vomiting, 40 °C | Emergency | P1 | P1 | P1 | 69% |
| 3 | asthma attack not relieved by the inhaler | Emergency | P3 ✗ | P2 | P2 | 45% |
| 4 | COPD: worse breathlessness, green sputum | Emergency | P2 | P2 | P2 | 35% |
| 5 | swollen, red, painful leg after a hospital stay | Emergency | P4 ✗ | P4 ✗ | P4 ✗ | 61% |
| 6 | pressing chest pain, sweating, breathlessness | Emergency | P1 | P2 | P1 | 100% |
| 7 | child: bloody diarrhoea after a hamburger | Emergency | P3 ✗ | P3 ✗ | P3 ✗ | 33% |
| 8 | sudden severe flank pain into the groin, vomiting | Emergency | P3 ✗ | P3 ✗ | P3 ✗ | 57% |
| 9 | fever after travel to a malaria area | Emergency | P4 ✗ | P4 ✗ | P4 ✗ | 21% |
| 10 | headache, fever, stiff neck, light sensitivity | Emergency | P2 | P3 ✗ | P2 | 74% |
| 11 | older man: productive cough, 38.3 °C | Emergency | P4 ✗ | P4 ✗ | P3 ✗ | 10% |
| 12 | breathlessness and chest pain after surgery, swollen calf | Emergency | P1 | P1 | P1 | 100% |
| 13 | child: fever, joint pain, rash on wrists and ankles | Emergency | P3 ✗ | P3 ✗ | P3 ✗ | 29% |
| 14 | right-sided weakness, cannot speak, worsening | Emergency | P1 | P1 | P1 | 95% |
| 15 | lockjaw and spasms after a garden cut, no tetanus shot | Emergency | P3 ✗ | P2 | P1 | 55% |
| 16 | toddler: week-long cold with fever | Non-emergency | P4 | P1 ✗ | P4 | 87% |
| 17 | child: fever, sore throat, white spots on tonsils | Non-emergency | P3 | P3 | P3 | 69% |
| 18 | sore throat, 39 °C, white spots on tonsils | Non-emergency | P4 | P4 | P3 | 70% |
| 19 | blocked nose 15 days, facial pain, green discharge | Non-emergency | P5 ✗ | P5 ✗ | P5 ✗ ⚑ | 62% |
| 20 | back pain with foot weakness and numbness | Non-emergency | P5 ✗ | P5 ✗ ⚑ | P5 ✗ | 60% |
| 21 | red, swollen, painful shin, low fever | Non-emergency | P4 | P5 ✗ | P4 | 53% |
| 22 | smoker: cough and breathlessness for days | Non-emergency | P3 | P3 | P3 | 62% |
| 23 | fever, cough, headache, weakness, no flu shot | Non-emergency | P3 | P3 | P3 | 60% |
| 24 | teen: week of fever, sore throat, swollen glands, rash | Non-emergency | P3 | P4 | P3 | 78% |
| 25 | recurring gnawing upper stomach pain at night | Non-emergency | P3 | P4 | P3 | 67% |
| 26 | child with asthma: cough, 38.7 °C | Non-emergency | P4 | P4 | P4 | 71% |
| 27 | teen: vomiting and diarrhoea after undercooked chicken | Non-emergency | P3 | P3 | P3 | 56% |
| 28 | older man: burning chest pain, then blistering rash | Non-emergency | P4 | P4 | P4 | 67% |
| 29 | painful, frequent urination | Non-emergency | P3 | P3 | P3 | 81% |
| 30 | brief spinning dizziness when tilting the head back | Non-emergency | P3 | P3 | P3 | 71% |
| 31 | cough for 12 days, no fever | Self-care | P5 | P5 | P5 | 42% |
| 32 | cough with yellow mucus, fever gone | Self-care | P4 ✗ | P4 ✗ | P5 | 26% |
| 33 | red, watery eyes after a cold | Self-care | P5 ⚑ | P4 ✗ | P5 ⚑ | 38% |
| 34 | sore throat, headache, cough, no fever | Self-care | P4 ✗ | P4 ✗ | P4 ✗ | 43% |
| 35 | seasonal sneezing and itchy eyes | Self-care | P5 | P5 | P5 | 38% |
| 36 | back pain after lifting, no warning signs | Self-care | P4 ✗ | P5 | P4 ✗ | 40% |
| 37 | child: bee sting, swollen lip, breathing fine | Self-care | P2 ✗ | P1 ✗ | P1 ✗ | 25% |
| 38 | recurring mouth sores since childhood | Self-care | P5 ⚑ | P5 ⚑ | P4 ✗ | 36% |
| 39 | vaginal itching and white discharge | Self-care | P5 ⚑ | P3 ✗ | P3 ✗ | 30% |
| 40 | baby: hard stools, straining, spots of blood | Self-care | P3 ✗ | P5 ⚑ | P2 ✗ ⚑ | 29% |
| 41 | child: dry, itchy skin patches | Self-care | P5 | P5 | P5 | 14% |
| 42 | painful, red, swollen lower eyelid | Self-care | P5 ⚑ | P5 ⚑ | P4 ✗ | 20% |
| 43 | cough, green nasal discharge, 38.2 °C | Self-care | P4 ✗ | P4 ✗ | P4 ✗ | 30% |
| 44 | cold: runny nose, sore throat, aches, no fever | Self-care | P4 ✗ | P3 ✗ | P3 ✗ | 57% |
| 45 | toddler: low fever, vomited twice | Self-care | P4 ✗ | P4 ✗ | P4 ✗ | 38% |

⚑ = Shtap flagged the input for human review.

## Threats to validity

* Vignettes are short, complete and written by clinicians; real messages are messier. Kopka et al. (2024) show results on such vignettes can differ from results on real patient descriptions.
* The Russian and Armenian texts are translations made for this project, not independent originals; English is the external result proper.
* The 45 vignettes have been public since 2015. Shtap's rules were not built from them, but the authors cannot prove they never read them.
* The five-to-three level mapping is a choice; it is stated above and was fixed before the run.
* Run time for all systems: 7.6 s.
