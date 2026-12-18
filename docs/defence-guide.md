# Defence guide: likely questions and where the answers are

Read this together with the code it points to. Every answer below can be checked in the repository.

## The defence in three pieces (about 8 minutes)

Build the talk around **one worked example, one confusion matrix and one failure-handling demo.**

**Before you start:** start from an empty database (the demo roster and accounts are created only when the database is empty, so shifts and alerts from a rehearsal would otherwise carry over), and run the server with short escalation timers so the failure demo fits the time slot:
```bash
rm -f triage.db triage.db-*
TRIAGE_ACK_TIMEOUT_CRITICAL=20 TRIAGE_ESCALATION_INTERVAL=2 make run
```
Open `/staff` as `dr.grigoryan` in one window and `/` in another.

**1. Worked example: NLP and explainability (3 min).**
Type the Armenian chest-pain message from `HOW_IT_WORKS.md` §5 (type it in full: the *Chest pain* example has no negated fever). Under *Patient details* enter age 58 and tick *Diabetes*, then press **Check urgency**. The result opens in a dialog and answers in Armenian. Open **Ինչպես է որոշվել** (*How this was decided*) and trace each line:
- the words «կուրծքս ուժեղ ցավում» → SNOMED 29857009 chest pain, with *severe* and *radiating*;
- «ջերմություն չունեմ» → fever **negated** by «չունեմ»;
- 60 + 14 + 6 + 3.6 burden + 12 + 8 + 6 from rules = 109.6, capped at 100 → P1.

Then press **Հերթագրվել** (*Request appointment*), enter any name and phone number, and press **Ուղարկել հայտը** (*Send request*): the booking is intercepted and the CRITICAL alert appears on the dashboard at once. Press **I'm handling this** on it, so this alert does not escalate in the background while you talk.

**2. Confusion matrix: how often it agrees, and where it misses (2 min).**
Show `docs/evaluation.md` §1–§3. They show the current run, so quote the blind run first (its figure is pinned in the Setup):
- 61/75 held-out inputs agree with *our* labels in the blind run (95% CI 66.7–94.7%, resampling whole vignettes);
- 23/25 vignettes get the same priority in all three languages (25/25 now);
- then the routing consequences of the blind run: 3 P1→P2 (booking still intercepted, alert HIGH not CRITICAL), and **1 real miss**: the Russian "6-week-old with fever" phrasing wasn't parsed for age, so the booking was not intercepted.
- then report §6.9: that miss and the English "isn't drinking" gap were fixed **after** the blind run, disclosed, and tested on new sentences. The current code scores 63/75, but that is not blind, so 61/75 stays the number.

Say the limitation before they ask: the labels and corpora are ours, so this is agreement, not clinical accuracy. **Then answer it yourself** with `docs/external-benchmark.md`: on the 45 published, physician-labelled vignettes used to audit symptom checkers, run once with a frozen protocol, Shtap scored 59%, against 53% for 22 commercial apps and 61% for 91 laypeople. Give the weak spot in the same breath: it recognised 53% of emergencies, fewer than laypeople (67%).

**3. Failure handling: the engineering beyond classification (2 min).**
Create a fresh emergency now (an alert from earlier would have escalated minutes ago). In the patient window pick the *Possible stroke* example (Russian), press **Check urgency**, then **Записаться на приём** (*Request appointment*), any name and phone, and **Отправить заявку** (*Send request*). On the dashboard the new CRITICAL card says **"Sent to Dr. S. Grigoryan"** (CRITICAL alerts skip the nurses). Don't acknowledge it. After about 20 s it changes to **"Moved up to Dr. L. Sargsyan"** (the senior on-call) live, with no refresh. Left alone, it is then re-sent to the senior on-call three times, 20 s apart, and stays overdue at the top of the queue. Then sign in as `admin` → *Audit log* to show `alert.created → alert.dispatched → alert.escalated`. Mention that the booking and its alert are written in one transaction, so a crash can never leave an intercepted booking without an alert (tested). Then close the loop on the dashboard: **I'm handling this**, **No answer** once ("1 unanswered call"), **Record outcome** → *Sent to emergency care*, tick *Safety-net advice given*, **Save and close**. Point at *Could not reach the patient*: it stays locked until three calls are logged. The *Response times* panel updates at once.

## Methodology

**"You report 100% accuracy. Isn't that overfitting?"**
Yes, on the development corpus, and the report says so. The number that matters is the **held-out corpus**: 61/75 inputs agree with our reference labels (95% CI 66.7–94.7%). It is protected by a checksum test (`tests/test_cross_lingual.py::test_heldout_corpus_is_frozen`), and v1 (commit `dd5897b`) scored 32/75 on it. It is not clean evidence of generalisation, though (see "Did the held-out set shape your lexicon?"), so for that we quote the external blind benchmark. → ADR-0006

**"Your 75 inputs are 25 vignettes in three languages. Aren't they dependent?"**
Yes. That's why the confidence interval resamples **whole vignettes** (cluster bootstrap) rather than treating 75 independent inputs. The resulting interval is wider than a naive Wilson interval (66.7–94.7% vs 71–89%). We also report per-language results (hy 21/25, ru 20/25, en 20/25) and cross-language agreement (23/25 vignettes get the same priority in all three).

**"97% urgent sensitivity hides P1→P2 errors, doesn't it?"**
Yes. 35/36 counts a P1 predicted as P2 as a hit. The report's routing table shows what each error does. P1→P2 (3 inputs) keeps the interception but sends a HIGH instead of a CRITICAL alert. Only 1 input loses the interception (Russian infant-age phrasing). The report now also headlines exact P1: 12/15 reference-P1 inputs are told to call an ambulance (the other 3 are the heart-attack self-report at P2). And the current 36/36 has an exact 95% interval of 73.5–100%, not "100–100%". → `evaluation.md` §1, §3

**"Who labelled the data?"**
For the development and held-out sets, we did (both authors), using MTS/ESI reasoning. It is the main threat to validity and is stated in the report. That is why there is also an external benchmark whose labels come from physicians (next question). The full fix is clinician labels on real messages plus Cohen's κ between raters. The first step is ready: `docs/clinician-review/` has a blind rating sheet in all three languages for the 25 held-out cases and the emergency rules, and `make clinician-score` computes the physician's agreement with us and with Shtap, listing every case where Shtap is less urgent than the physician. If a physician has filled it in by the defence, quote that result; if not, say it is ready and not yet done.

**"25 cases is tiny, and you wrote them yourselves."**
Agreed, so we added cases we did not write: the 45 vignettes of Semigran et al. (BMJ 2015), compiled and labelled by physicians and used since then to audit symptom checkers. We ran them once, in English (the published lay wording, verbatim) and in Russian and Armenian machine translation, with the protocol and the level mapping frozen in the data file before the run (`tests/test_external_benchmark.py` guards it). Public datasets on the same vignettes give the comparators.
* Overall: **59%** of 135 inputs (CI 47–72%; English 60%) vs 53% for 22 apps (2020) and 61% for 91 laypeople.
* Non-emergency cases: 82%, best of the three. Self-care: 42% (Shtap books everyone, so P5 stands in for "stay home").
* **Emergencies: 53% recognised**, vs 57% and 67%. 8 of 45 emergency inputs got an ordinary appointment: suspected DVT after a hospital stay, fever after malaria-area travel, an older man's cough with fever. Context-dependent warning signs are not modelled.
* That run is frozen (`docs/external-benchmark-blind.md`) and is the number we quote. → REPORT §6.10. `make external-check` proves the texts, labels and comparator counts match the sources.

**"Then you fixed what the benchmark found. Isn't that tuning on the test set?"**
It would be if we quoted the new number as the result, so we don't. The blind 59% stays the headline. Each fix was tested on new development sentences in our own words (19 vignettes × 3 languages), never on the benchmark's text, and the external file is checksum-locked. Re-run afterwards, the same vignettes give 76%, 80% of emergencies, no emergency booked without an alert, and 45/45 consistent across languages. We call that "not blind" in every document, because we chose the fixes after seeing the failures. The held-out result did not move (63/75), so the fixes did not break anything else. What we fixed: context the rules couldn't see (a recent operation or hospital stay before a swollen leg, malaria travel before a fever), negated lists, a "history of" cue that reached too far, «нос не дышит», lockjaw, and four false matches. What we kept on purpose: renal colic P3, an older man's chest infection P3 (CRB-65 = 1), lip swelling after a sting P2. → REPORT §6.11

**"Isn't comparing with apps unfair?"**
It is indicative, and the report says so: the apps asked follow-up questions and the laypeople read the case, while Shtap reads one message and asks nothing back. The point is the range, not a ranking.

**"Why weighted kappa?"**
Triage levels are ordinal: calling a P1 a P2 is less wrong than calling it a P5. Linear weighting reflects that.

**"What are the remaining errors?"**
The blind run had 14 (`docs/evaluation.md` now shows the current run's 12: the same list without the last two):
* "Heart attack" (3 inputs, one per language) is given P2 where our label said P1. ESI itself puts suspected ACS at level 2, so this is a labelling disagreement. The booking is still intercepted.
* Back and knee pain (6 inputs) come out P5 instead of P4, which is a debatable boundary.
* Renal colic (3 inputs) comes out P2 instead of P3: over-triage, so the booking is intercepted unnecessarily.
* One Russian genitive age form ("ребёнка 6 недель") was not parsed, so an infant with fever got P4. This was the one missed interception.
* The English contraction "isn't drinking" was not recognised as a dehydration sign (the lexicon knew "not drinking"), so a child got P4 instead of P3 and staff were not notified.

The first three are labelling questions or safe over-triage, and we left them. The last two were real gaps. Leaving a known infant-safety bug in a triage tool to protect a metric would be the wrong call. So we reported them first, then fixed them in lexicon 2.2.0 with new development sentences as tests, and the report keeps the **blind** 61/75 as the result (§6.9). The current 63/75 is shown, labelled "not blind". All 9 remaining under-triaged inputs are the disputed heart-attack and back/knee labels.

**"Did you try to break it?"**
Yes, before the defence (report §6.8). We ran 53 inputs an examiner might try. 16 came back too low; the worst were "gunshot wound to the chest" at P4 and "I took a whole bottle of pills" at P5, where the fuzzy fallback even matched "pills" to *chills*. Lexicon 2.1 / rules r3 fix 12: penetrating and high-energy injury modifiers with their own floors, more overdose phrasings, "pills" barred from fuzzy matching, and "after giving birth 2 weeks ago" now dates the birth, not the bleeding. The other 4 are deliberate rules: a self-reported heart attack is P2 (ESI level 2), and choking or facial swelling without breathing difficulty is P2. Every fixed case is a test in three languages, with look-alikes that must stay low ("a stabbing headache"). The frozen held-out set was not touched, and its result is unchanged. Try any of them live: `gunshot wound`, `I took a whole bottle of pills`, «Болит сердце». → `tests/data/adversarial_cases.yaml`

Then a **second round** (report §6.12): 75 inputs a clinician on the jury might type, in all three languages. 16 disagreed with the level we expected. The worst: "I can't feel my legs after falling off a ladder" got P4 (and in Russian the «не» of «не чувствую ног» negated the fall four words later); "I took 30 paracetamol tablets", a snake bite, testicular pain and a nosebleed that won't stop were not recognised at all. SNOMED CT subset 2.3 / lexicon 2.5 / rules r6 add ten concepts (each verified against the release), thirteen rules, family history and a negation-scope fix. All 75 now pass, and the held-out (63/75) and external (76%) results did not move. Say the honest part yourself: **every round finds new gaps**, which is exactly why the next step is cases written by clinicians, not by us. Try live: `I can't feel my legs after falling off a ladder`, `took 20 sleeping pills`, «Меня укусила змея», `my water broke at 34 weeks`.

And a **third round** (report §6.14), which read the whole code base: classic red flags were still too low (a rash that doesn't fade under a glass with fever P4, a bee sting with a tight throat and wheezing P3, cut wrists that won't stop bleeding P3), "a nosebleed and a bit dizzy" got an ambulance, one typo per input lowered urgency on 22 of 75 held-out inputs, and 13 of the 85 rules never fired on any corpus input. SNOMED CT subset 2.4 / lexicon 2.6 / rules r7 fix them: two concepts, eleven rules, a typo layer and a test for every rule. The regression set is now 52 vignettes × 3 (156/156), and the held-out (63/75) and external (76%) results did not move.

And a **fourth round** (report §6.15): 74 emergencies and ordinary messages written the way a clinician would type them. 15 fell outside their acceptable level, and 5 of those were emergencies booked with no alert: a rash that doesn't fade when pressed in Russian and Armenian wording, "my baby has been vomiting green", tearing pain between the shoulder blades. "He collapsed and isn't responding" was P3, and "fever not responding to paracetamol" was P1. Subset 2.5 / lexicon 2.7 / rules r8 fix them, and the 102 probe cases are now a test. Say the honest part: the first run, 15 of 74, is the figure; 0 of 74 now is fit, because we fixed against it.

**"Did you test it on what real patients write?"**
Yes, and say the number first: **41% blind** (report §6.16). RepVig is 45 posts in which real people described their symptoms on Reddit, each given a level by two physicians (Kopka et al., *Scientific Reports* 2024); 44 could be retrieved. On the same posts laypeople scored 62%, symptom-checker apps 68% and LLMs 68%. Shtap intercepted both emergencies; its errors were words it didn't know (lumps, missed periods) and words it misread ("tried" became "tired", "this has me confused" became confusion). We fixed what generalises and reran: 57%, not blind. What it shows: the lexicon was built on short messages, and real people write long, anxious posts. That is why staff make every decision and a request with nothing recognised goes to a nurse, and why the next step is more real messages, frozen before we look at them.

**"You used Reddit posts. Is that ethical?"**
They are public posts already sampled and published by the RepVig researchers. We store only the links, the physicians' levels and a hash of each text, never the texts; the script downloads the archived copy to the user's own machine, and the report shows case numbers, not posts.

**"What if a patient makes a typo?"**
Since lexicon 2.6 a typo layer (`app/nlp/spelling.py`) corrects a word nothing reads by one swap of neighbouring letters, or one missing or extra letter, towards a stem taken from the lexicon's own patterns. It is cautious because a wrong correction invents a symptom: no wrong-letter corrections ("fewer" never becomes "fever"), the first letter must match, short stems allow only swaps, and a correction is kept only if some pattern then reads the word. The highlight stays on what the patient typed, marked approximate. With one swapped pair of letters per input, 73/75 held-out inputs keep their level (52/75 without the layer, 16 urgent ones dropping); development 212/213 vs 164/213. It is not blind (designed after the review), and a wrong letter or two errors in one word are left to the fuzzy fallback. → `evaluation.md` §8, `tests/test_spelling.py`

**"Is every rule tested?"**
Yes, since the third review. `tests/test_rule_coverage.py` gives each of the 102 rules one plain input that must fire it, and fails if a rule is added without one. Before, 13 of the 85 rules fired on no corpus input and 12 were named in no test, so a typo in a rule's condition could have gone unnoticed. Writing the triggers found one real gap: "he has been seizing" was not recognised.

**"My father died of a heart attack. Does that alert the doctor?"**
No longer. That was a real error found in the second review: Shtap read negation and time but not *who* had the condition. Now a relative's past heart attack or stroke ("my father died of", «у отца был инфаркт», «մայրս ինսուլտ է տարել») and "runs in the family" are history, the third property of ConText (Harkema 2009, which the report cites). Two safeguards: a present-time cue still wins ("my mother had a stroke **an hour ago**" → P2), and only named diagnoses are affected, never symptoms or a spouse ("my husband had a seizure" → P2, because people book for their family). A bare "my mother had a stroke", with no time, is read as history and held for a nurse, not booked. → `tests/test_nlp.py::TestFamilyHistory`

**"Wasn't the held-out set used indirectly?"**
Yes, and the report says so (§5.1, §8, §6.9, §6.14). Its sentences never fed the thresholds. Two of v2's held-out errors were fixed only after the blind result was recorded, and that is disclosed. Also, v1 was scored on it first, and we then wrote the development corpus to cover the phenomena behind v1's failures (choking, postpartum bleeding, past history…). About half of the held-out vignettes have a development counterpart of the same phenomenon, in different words. So the v1 → v2 jump (32 → 61/75) is optimistic, and measuring any later change needs a fresh held-out set.

**"Did the held-out set shape your lexicon?"**
Yes, partly, and the third review found it (report §6.14). The held-out file was committed together with the v2 lexicon, and the earlier history was squashed, so git cannot show it was frozen first. That lexicon has 16 patterns that match held-out wording no development sentence contained ("торчит кость", "inhaler isn't helping", "won't stop"). So 61/75 is agreement on wording we had seen; the generalisation figure is the external blind benchmark, 59% on 45 vignettes physicians wrote. A fresh held-out set written by someone outside the project would settle it. → `evaluation.md` Setup and §11

**"The task says HuggingFace transformers. Do you use them?"**
Yes. The semantic layer has a HuggingFace backend: `paraphrase-multilingual-MiniLM-L12-v2`, run from its official int8 ONNX export. That is 118 MB, ONNX Runtime and no PyTorch, and it starts in under a second. Run it locally with `make install-ml` and `TRIAGE_SEMANTIC_BACKEND=transformer`. For a Docker image with the model inside, use `make docker-hf` (`--build-arg SEMANTIC_BACKEND=transformer`); CI builds that image and runs it with no network. It is tested (`tests/test_transformer.py`, 9 tests once `make install-ml` is done) and evaluated next to the default. Its threshold was tuned like the default's, on development data only (`docs/tuning.md`). The brief says "transformers **or** fine-tuned regex-semantic classifiers", and we built and measured both. Production uses the regex-semantic engine because the data says so. On the development probes MiniLM recovers 7 of 34 misspellings and paraphrases, against 20 for the char trigrams, and none that the trigrams miss (6 of its 7 come from the typo layer, which runs before either fallback). On held-out all three variants agree on 63/75, with no input where they differ. Switching costs one environment variable. → ADR-0001, `docs/tuning.md`, `evaluation.md` §5–6

**"What does 'fine-tuned' mean for a regex classifier?"**
The fuzzy layer accepts a match only above a similarity threshold. `scripts/tune.py` sweeps that threshold on development data only: the level corpus (369 inputs) plus 63 probes (34 misspellings or paraphrases the regex misses, 29 look-alikes and non-medical messages that must not match). The objective is no lost triage decisions first, then the most net correct matches, then the middle of the best range. The chosen thresholds are the defaults (0.64 for char trigrams, the middle of 0.62–0.66; 0.97 for MiniLM), and `tests/test_tuning.py` fails if a default leaves the tuned range. The lexicon and rules were also developed against the development corpus. We did not fine-tune MiniLM's weights: 123 development vignettes are far too few, and the brief asks for one or the other. → `docs/tuning.md`

**"Is it really built on SNOMED CT, or did you just copy some codes?"**
Both the codes and the structure come from the release. `scripts/snomed_sync.py` checks every concept against the 2026-07-01 International Edition through a FHIR terminology server: the concept must be active and its name must match. It also stores each concept's IS-A ancestors (285 concepts up to the root). Rules can be written with SNOMED's own constraint syntax, `<< 131148009 |Bleeding|`, and are expanded through that hierarchy. So the shock rule (`BLEED_SHOCK_SIGNS`: bleeding with fainting or confusion → P1) covers coughing up blood because SNOMED files it under *Bleeding*, not because we listed it. It cuts both ways: the same expansion also covered a nosebleed, so "a nosebleed and a bit dizzy" got an ambulance until r7 split dizziness off into a P2 rule (heavy, unstoppable or gastrointestinal bleeding with dizziness stays P1). The first run caught seven errors the check digit couldn't: an inactive code, two codes that named a different concept (Hemiplegia instead of hemiparesis, Facial palsy instead of facial weakness) and four outdated names. All are fixed, and the app now refuses to start on a mismatch. It is a 79-concept subset, not the full terminology, because the full release needs a licence. The ten concepts added after the second adversarial review and the two after the third (non-blanching rash, self-inflicted injury) went through the same check before use. The *Is a* column on the Knowledge page shows the hierarchy. → `make snomed-check`, report §6.9

**"Why not a neural model / BERT / an LLM?"**
There is no labelled Armenian triage data to train or validate one. Every decision must be explainable point by point, and the system must be deterministic for an audit. An embedding model is supported as an optional fallback (`TRIAGE_SEMANTIC_BACKEND=transformer`). The ablation shows that the fallback adds nothing on these corpora, and it once caused a dangerous error (it dropped a negation), which is why it now has a polarity guard. → ADR-0001, `app/nlp/semantic.py`

**"In 2026, why not just use ChatGPT?"**
We tested exactly that (report §6.13, `docs/llm-comparison.md`): the same cases, the same five levels, plain ChatGPT, each batch asked twice.
* **Be honest first:** on the physicians' cases ChatGPT is more accurate, 81% against our 76%, and recognises more emergencies, 93% against 80%. We don't claim otherwise.
* **Then the point:** asked the same thing twice, ChatGPT changed **18 of 210** answers, **6 of them across the line** between "stop the booking" and "book it", including emergencies moved below it; for some cases its level depended on the language. Shtap changed **0 of 210** and gives the same level in all three languages (45/45 vs 41/45).
* **For a booking system that matters more:** a decision that changes when you press Retry cannot be audited, and every ChatGPT answer means sending the patient's health data to an outside company (Armenian law treats health data as a special category).
* **The literature agrees** (report §2): in a 2026 *Nature Medicine* trial with 1,298 people, members of the public helped by an LLM chose the right action no more often than people without one; another 2026 *Nature Medicine* study found ChatGPT Health under-triaged about half of emergencies. And in the 2024 SNOMED CT entity-linking challenge, a mainly dictionary-based system beat the encoder and LLM entries.
* **Where an LLM belongs:** as a second reader that can only send a message to a nurse, never lower a level; the rules keep the decision (report §10).

**"ChatGPT was more cautious on your held-out set. Isn't that better?"**
On our own held-out cases ChatGPT agreed with our labels less often (42–45/75 vs 63/75), almost always by choosing a *more* urgent level. Our labels are our own, so this shows it is more cautious, not that it is wrong. But over-triage has a cost: it raised 8–10 non-urgent cases to P1–P2, each one an intercepted booking and a staff alert. Clinician labels would settle who is right.

**"How is this different from existing symptom checkers?"**
Published audits test symptom checkers the same way we test Shtap: written vignettes with reference dispositions. One audit of 23 checkers found appropriate triage advice in 80% of emergent cases and was risk-averse overall (Semigran et al., BMJ 2015). Those tools only advise the patient. Shtap's output changes what happens to the booking and alerts staff, with escalation if nobody responds, and it reads Armenian and Russian, for which no comparable tool or labelled corpus exists that we know of. → `REPORT.md` §2

## Architecture

**"Draw the architecture."**
The layers are api → orchestration → domain ← persistence. The domain has no framework imports, and `container.py` is the only place that chooses concrete classes. → `docs/architecture.md` §2, ADR-0002

**"What happens if the server crashes with a CRITICAL alert queued?"**
Nothing is lost. The database is the source of truth, and at start-up `AlertService.start()` re-queues every `QUEUED`/`UNASSIGNED` alert. This is tested (`test_queued_alerts_survive_restart`) and was demonstrated with `docker compose restart`.

**"Two things change the same alert at the same time?"**
Optimistic locking: `UPDATE … WHERE version = :loaded`. On conflict the service reloads and re-applies. The race between an acknowledgement and a dispatch is reproduced in `test_dispatch_never_overwrites_a_concurrent_acknowledgement`. Why not `SELECT FOR UPDATE`: SQLite lacks it, and it would hold locks during network calls. → ADR-0003

**"What if nobody is on duty?"**
The alert becomes `UNASSIGNED`, is shown in red on the dashboard, and is retried by the watchdog and immediately when someone starts a shift. In v1 such an alert was never delivered. → `test_unassigned_then_delivered_when_someone_comes_on_duty`

**"The NLP is CPU-bound and FastAPI is async. Doesn't it block?"**
It runs in a worker thread (`asyncio.to_thread`), so the event loop keeps serving SSE streams and other requests. One assessment takes about 2 ms (median, warm, typo layer included; the first call is slower). For heavy load, a process pool or more replicas would be the next step.

**"How does it scale to several servers?"**
Three components are in-process: the event bus, the rate limiter and the dispatch queue. Each sits behind an interface, and the documented replacements are Redis pub/sub or PostgreSQL LISTEN/NOTIFY, Redis, and `SELECT … FOR UPDATE SKIP LOCKED`. That last one is not a contradiction of the answer above: it would only *claim* a queued alert for one dispatcher, in a short PostgreSQL transaction with no network call inside it, and the version check would still guard every change to the alert. → `docs/architecture.md` §8

**"Why SSE and not WebSockets?"**
Traffic is one-way, server to client. SSE is plain HTTP and reconnects automatically. Reading it with `fetch` keeps the token in a header rather than in the URL. → ADR-0004

**"Why do the tests use a temporary file instead of an in-memory database?"**
In-memory SQLite has to share one connection. When the dispatcher and a request handler used it concurrently, one session's rollback erased the other's write. We found this in testing and now test against conditions like production. → ADR-0003

## The doctor's side

**"How does a doctor even know there is an alert?"**
Four layers, most urgent first (report §7):
* **The dashboard**, live over SSE: the card appears at once with a countdown ring, a toast pops up, and the tab title shows the waiting count.
* **Sound and desktop notifications**, which each clinician turns on for their own device ("Notify me on this device"). They fire for critical and high alerts only; a desktop notification appears when the tab is in the background.
* **Telegram** (optional): the clinician the alert is assigned to gets a message, again on every escalation and reminder. Each clinician connects their own Telegram from the dashboard (QR code → the clinic's bot → *Start*). We chose Telegram because its bot interface is free with no business verification. Viber bots now cost €100 a month, and WhatsApp needs Meta-approved templates.
* **Escalation** if nobody acknowledges: nurse → physician → senior on-call (1 / 5 / 30 min, demo defaults), then three reminders.

Normal alerts stay on the dashboard on purpose: alarm fatigue is the commonest contributing factor in alarm-related harm (Joint Commission Sentinel Event Alert 50).

**"Isn't sending patient data to Telegram a privacy problem?"**
We send none. The message is "CRITICAL alert · P1, acknowledge within 55 s, open Shtap, Ref ALR-…": no name, phone, words or findings. The same goes for desktop notifications, which can appear on a locked screen. Acknowledging happens on the signed-in dashboard, so identity comes from the account, not from a chat. The bot token is part of Telegram's URL, so the code strips it from every error, the HTTP client's request logging is off, and a log filter masks anything shaped like a token (tested: without the filter the token would appear in the log). This follows NHS England's guidance on minimising patient data in messaging, and Armenian law on special-category data.

**"What happens after 'I'm handling this'?"**
Before, nothing: the app itself said it didn't record the outcome. Now the loop is closed (report §7):
* **No answer** logs each unanswered call.
* **Record outcome** offers six choices taken from the NHS Wales 111 final-outcome categories: sent to emergency care, seen or booked today, appointment booked, advice given, could not reach the patient, other.
* **It refuses to close a request silently.** "Could not reach" needs three logged calls, as in NHS 111 and GP call-back practice, and for an urgent request a note on what was done next. "Other" needs a note.
* A tick records **safety-net advice** ("call again or 103 / 112 if worse").
* The patient's tracker then says "dealt with" plus that advice, never the clinical outcome.

The principle is the Joint Commission's closed loop: "sent, received, acknowledged, and acted upon". Try it live: *In progress* → **No answer** → **Record outcome**.

**"How do you know the team is fast enough?"**
The *Response times* panel shows the last 24 hours per priority: alerts, median time to pick up, and how many were picked up within their window. The API (`GET /alerts/metrics`) adds the 90th percentile, time to first contact, time to resolve and overdue alerts.
* Time to first contact is the NHS 111 call-back clock: it stops at the first call, answered or not.
* Everything is measured from the moment the alert was raised, because that's when the patient starts waiting.

**"How would a real clinic add its doctors? Your demo accounts are refused in production."**
With `scripts/manage_staff.py`, run on the server inside the container: `add --username dr.avagyan --name "Dr. A. Avagyan" --role physician --staff-id D-03 --languages hy,ru`.
* The role sets the step in the on-call chain; languages steer who gets which patient.
* New clinicians start off shift.
* The password is typed twice at a hidden prompt: at least 10 characters, never containing the username (NIST SP 800-63B), stored as scrypt.
* `deactivate` blocks sign-in and ends the shift of someone who left, so no alert goes to them, while the history stays for the audit.
* Every change is in the audit log.
* A test builds a team from an empty database and checks that the new doctor receives the page.

**"How does a doctor connect Telegram? Do you collect their phone numbers?"**
No phone numbers. The doctor presses *Connect Telegram* on the dashboard and scans the QR code; it opens the clinic's bot with a one-time code, and pressing *Start* links that chat to their account. The code is random (192 bits), works once, expires after 10 minutes and is stored only as a hash, so someone who sees an old QR code cannot use it. The dashboard shows the Telegram name it linked, so the doctor can check it is theirs. *Disconnect* on the dashboard or `/stop` in the chat removes it, and every link and unlink is in the audit log. Shtap reads the bot's messages by long polling, so it needs no public webhook.

**"What if a doctor closes the browser?"**
Then the dashboard, sound and desktop notification can't reach them. That's why escalation exists, and why Telegram reaches the phone. Push to a locked phone without Telegram (Web Push, which on iPhone needs the site installed as an app) is future work, and we say so (report §8, §10).

## Security

**"Can a nurse acknowledge an alert as a doctor?"**
No. Identity comes only from the JWT, and extra body fields are rejected with 422 (`test_cannot_acknowledge_as_someone_else`). In v1 this was possible.

**"How are passwords stored?"**
scrypt with a random salt, parameters stored alongside the hash, constant-time comparison, and the same response time for unknown users (`app/core/security.py`).

**"Can a JWT be revoked?"**
Not before it expires (8 h). This is a known trade-off. The production path is hospital SSO (OIDC) with short-lived tokens. → ADR-0005

**"What stops someone deploying with the demo passwords?"**
`TRIAGE_ENV=prod` refuses to start if demo accounts are enabled, the secret is weak, or the database is in-memory (`Settings.validate`, tested).

**"But your live demo has demo accounts with a published password."**
On purpose: shtap.doq.am is a public demo for this defence, so it runs in demo mode with the published accounts and holds no real patient data. A real clinic would run `TRIAGE_ENV=prod`, where those accounts are refused at start-up. Even the demo uses a token-signing secret generated on the server (it never leaves it), HTTPS, and rate limits on the public endpoints.

**"Is patient data logged?"**
No. Logs contain IDs, SNOMED codes and levels only, and webhooks carry no free text.

## Clinical

**"Why can a rule only raise urgency?"**
Safety floors make sure a high-risk pattern (for example fever in an infant under 3 months) can never be averaged away by other mild findings. Ambiguity resolves towards over-triage, which costs capacity, while under-triage can cost lives.

**"'I had chest pain last year' — is that urgent?"**
No. Temporality marks it as past history, but only if no present-time cue appears in the same clause: "chest pain *since* last year" stays current. And "last week I had chest pain, now it is back" is current again (lexicon 2.6). → `TestTemporality`

**"Would it catch a non-blanching rash, anaphylaxis after a sting, or the worst headache ever?"**
Yes, since rules r7; before the third review it did not. A fever with a rash that doesn't fade under a glass is P1, and the rash alone P2 (NICE NG240). Wheezing, breathlessness or collapse after a sting, peanuts or an injection is P1 (WAO 2020 criterion 2), while a swollen lip with normal breathing stays P2. "The worst headache of my life" or "never had one like this" is P2, a possible subarachnoid haemorrhage (NICE CG150). Try live: `My child has a fever and a rash that doesn't fade under a glass`, `Stung by a bee, my throat feels tight and I'm wheezing`, `The worst headache of my life`. Since rules r8 it also reads the wording a fourth review found missing: «сыпь, которая не проходит при нажатии», «ցան, սեղմելիս չի անցնում».

**"I just typed an emergency and it got it wrong. Isn't that dangerous?"**
Don't argue; it is the right question. Open the explanation: it shows which words it read and which rules fired, so the cause is visible in seconds (ChatGPT can't show you that). Then say three things. (1) A lexicon has a long tail; four rounds of review each found more, the last 15 of 74 in a clinician's wording (report §6.15). (2) That is why it never stands alone: when it recognises nothing it holds the request for a nurse instead of booking it, the emergency bar with 103 / 112 is on every page, and staff make every decision. (3) The fix is one phrase and one test, and the probe file keeps it fixed. Offer to show the test file.

**"What else would a doctor type that you now catch?"**
Try live: `He collapsed and isn't responding` (P1), `Sudden tearing pain between my shoulder blades` (P2), `My baby has been vomiting green` (P2), `Sore throat, I can't swallow my own spit` (P2), `I fell and my wrist looks bent the wrong way` (P3), `I can't pee since this morning` (P3). And the false alarm it no longer raises: `Fever not responding to paracetamol` (P4, not an unresponsive patient).

**"Is this a medical device?"**
The prototype is a research demo that is not on the market, with no real patient data. A version used in a clinic would be one; see *Regulation, data and ethics* below for the classes, and report §9.

**"What if the server crashes right after a patient is told staff were alerted?"**
The booking, its alert and both audit entries are committed in **one transaction**, and the alert is queued only after the commit. A crash before the commit leaves nothing. A crash after it leaves a `QUEUED` alert that start-up recovery dispatches. Both are tested (`TestBookingAlertAtomicity`), and the restart case was also checked on Docker + PostgreSQL. An external review of the docs found the earlier three-transaction version; it is now fixed.

## Regulation, data and ethics

Full text with sources: report §9.

**"What class of medical device would it be?"**
* **EU (MDR, Rule 11):** software whose output drives decisions is class IIa; IIb if a wrong decision could seriously harm; III if it could kill. Triage that can delay an emergency is **at least IIb**. (Commercial triage products report IIa or IIb certification.)
* **Armenia (Eurasian Economic Union rules, Decision 65 of 2023):** software for emergency care is "category A": **class 2b** if a clinician confirms the output, **class 3** if it calls for immediate action by itself. The rules make AI software automatically class 3, but they define AI as finding solutions "without a predetermined algorithm", and our rules are a predetermined algorithm.
* **The important part:** those rules say category A software is used **only by trained medical workers**. That is exactly why Shtap's design leaves every decision to staff: the patient only hears "call 103 / 112" or "we will call you back". Before real use, what we show patients would have to be reviewed. We have not done any conformity assessment.

**"Does the EU AI Act apply?"**
Annex III lists "emergency healthcare patient triage systems" as **high-risk**; after the 2026 amendment those duties start on 2 December 2027. But the Act's definition excludes systems built only on rules written by people (recital 12): that is our default engine. The optional MiniLM backend is machine-learned, so it would count. The Act doesn't apply in Armenia; we use it as the most detailed benchmark.

**"What about patient data?"**
Armenia's Law on Protection of Personal Data (2015) makes health data a **special category**: it needs the person's consent, and the Personal Data Protection Agency must be notified **before** processing starts. A real deployment needs a consent tick-box and that notification. What we already do: logs and webhooks carry IDs, codes and levels but no free text; a reference number shows the stage, never names or symptoms; the demo holds no real data; and Shtap runs on the clinic's own server, so nothing is sent to an outside AI company.

**"Do you need a SNOMED CT licence? The codes are on GitHub."**
Since March 2026, SNOMED's free **Global Patient Set** covers every concept ID and English name, so publishing those is fine with the trademark notice we have. Our Armenian and Russian words are our own lexicon, mapped to the IDs. The stored IS-A relationships are not in the free set, so production use needs a licence, which the README says.

**"Who is responsible if it gets it wrong?"**
Clinically, the clinician: Shtap orders the queue and alerts staff, and whenever it stops a booking a person is alerted. Every decision, alert, escalation and acknowledgement is in the audit log, with the knowledge versions that produced the level, so any case can be reconstructed. For a real product, the manufacturer carries the responsibility under medical-device law; that is part of why it isn't one yet.

**"Is it ethical to let software triage patients?"**
We checked it against the WHO's six principles for AI in health: staff keep the decision (autonomy); rules can only raise urgency and unclear text goes to a nurse (safety); every point is shown (transparency); audit log and versions (accountability); three languages including Latin-letter typing (inclusiveness); versioned knowledge with regression tests (responsiveness). The honest risks are automation bias, staff trusting a confident level too much, which is why every level comes with its reasons, and labels not yet set by clinicians.

**"Why does it say 103 / 112 and not 911?"**
103 is the ambulance in Armenia, and 112 is the unified emergency number. An earlier version said 911 (the old rescue-service number); we changed it.

## Numbers to remember

| | |
|---|---|
| Held-out agreement | **61/75 blind** (95% CI 66.7–94.7%, vignette bootstrap); 63/75 after the 2 disclosed fixes (not blind); v1 32/75; keyword baseline 17/75. Not clean evidence of generalisation: 16 lexicon patterns match held-out wording |
| Urgent (P1/P2) flagged | blind 35/36: 3 P1→P2 (still intercepted), 1 missed interception (since fixed); current 36/36 (exact 95% CI 73.5–100%); exactly P1: 12/15 |
| External benchmark (45 published vignettes, physician labels) | **blind: 59%** (CI 47–72%) vs 22 apps 53%, 91 laypeople 61%; emergencies 53% (apps 57%, laypeople 67%); 8/45 emergency inputs booked with no alert. After the fixes, not blind: 76%, emergencies 80%, 0/45 unalerted |
| Same priority in all 3 languages | 23/25 vignettes blind; 25/25 now; external: 33/45 blind, 45/45 after the fixes |
| Under-triage (held-out) | 11 / 75 blind (v1: 38); 9 now, all disputed labels |
| Tests | 1,681 backend (every one of the 102 rules has a trigger test), 79 frontend, 106 browser; 96.5% branch coverage; load test; `npm audit`: 0 known vulnerabilities |
| Knowledge base | 83 SNOMED CT concepts verified against the 2026-07 International Edition (+ 301-concept IS-A hierarchy), 102 rules, 1,310 lexicon matchers, 3 languages |
| Real patients' words (RepVig, 44 posts) | **41% blind** (CI 26–57%) vs laypeople 62%, apps 68%, LLMs 68%; both emergencies intercepted; 57% after fixes, not blind |
| Clinical probe (fourth review) | first run: 15/74 outside the acceptable level, 5 emergencies booked with no alert; now 0/74 (fixed against it, so not blind) |
| Tuned thresholds | char trigrams 0.64, MiniLM 0.97 (development data only) |
| One typo per input | held-out 73/75 keep their level with the typo layer, 52/75 without; development 212/213 vs 164/213 |
| Adversarial review | 1st: 53 inputs, 16 too low → 12 fixed, 4 deliberate rules. 2nd: 75 clinician-style inputs, 16 wrong → 14 fixed, 2 deliberate ("I can't breathe" = P2). 3rd: red flags, typos, untested rules → 2 concepts, 11 rules, typo layer. Regression set 156/156 |
| Against plain ChatGPT (same cases) | external: 76% vs 81%; emergencies 80% vs 93%; answer changed on Retry: **0/210 vs 18/210** (6 across the urgent line); same level in 3 languages: 45/45 vs 41/45 |
| Doctor's side | outcome categories: 6 (NHS Wales 111); "could not reach" after **3** calls (+ a note if urgent); alerts reach staff by dashboard, sound, desktop notification, Telegram (critical/high only, no patient data); response times per priority |
| Latency | ≈ 2 ms median per assessment (warm, no HTTP, typo layer included); HuggingFace fallback (int8 ONNX) ≈ 3.6 ms |
