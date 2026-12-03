# Defence guide: likely questions and where the answers are

Read this together with the code it points to. Every answer below can be checked in the repository.

## The defence in three pieces (about 8 minutes)

Build the talk around **one worked example, one confusion matrix and one failure-handling demo.**

**Before you start:** run the server with short escalation timers so the failure demo fits the time slot:
```bash
TRIAGE_ACK_TIMEOUT_CRITICAL=20 TRIAGE_ESCALATION_INTERVAL=2 make run
```
Open `/staff` as `dr.grigoryan` in one window and `/` in another.

**1. Worked example: NLP and explainability (3 min).**
Type the Armenian chest-pain message from `HOW_IT_WORKS.md` §5 (type it in full: the *Chest pain* example has no negated fever). Under *Patient details* enter age 58 and tick *Diabetes*, then press **Check urgency**. The result opens in a dialog and answers in Armenian. Open **Ինչպես է որոշվել** (*How this was decided*) and trace each line:
- the words «կուրծքս ուժեղ ցավում» → SNOMED 29857009 chest pain, with *severe* and *radiating*;
- «ջերմություն չունեմ» → fever **negated** by «չունեմ»;
- 60 + 14 + 6 + 3.6 burden + 12 + 8 + 6 from rules = 109.6, capped at 100 → P1.

Then press **Հերթագրվել** (*Request appointment*), enter any name and phone number, and press **Ուղարկել հայտը** (*Send request*): the booking is intercepted and the CRITICAL alert appears on the dashboard at once.

**2. Confusion matrix: how often it agrees, and where it misses (2 min).**
Show `docs/evaluation.md` §1–§3:
- 61/75 held-out inputs agree with *our* labels (95% CI 66.7–94.7%, resampling whole vignettes);
- 23/25 vignettes get the same priority in all three languages;
- then the routing-consequence table. 3 P1→P2 (booking still intercepted, alert HIGH not CRITICAL), and **1 real miss**: the Russian "6-week-old with fever" phrasing isn't parsed for age, so the booking is not intercepted.

Say the limitation before they ask: the labels and corpora are ours, so this is agreement, not clinical accuracy.

**3. Failure handling: the engineering beyond classification (2 min).**
Leave the chest-pain alert from step 1 unacknowledged. After about 20 s the card changes to **"Moved up to Dr. L. Sargsyan"** (the senior on-call) live, with no refresh. Then sign in as `admin` → *Audit log* to show `alert.created → alert.dispatched → alert.escalated`. Mention that the booking and its alert are written in one transaction, so a crash can never leave an intercepted booking without an alert (tested).

## Methodology

**"You report 100% accuracy. Isn't that overfitting?"**
Yes, on the development corpus, and the report says so. The number that matters is the **held-out corpus**: 61/75 inputs agree with our reference labels (95% CI 66.7–94.7%). It was frozen before any v2 change and is protected by a checksum test (`tests/test_cross_lingual.py::test_heldout_corpus_is_frozen`). v1 (commit `dd5897b`) scored 32/75 on it. → ADR-0006

**"Your 75 inputs are 25 vignettes in three languages. Aren't they dependent?"**
Yes. That's why the confidence interval resamples **whole vignettes** (cluster bootstrap) rather than treating 75 independent inputs. The resulting interval is wider than a naive Wilson interval (66.7–94.7% vs 71–89%). We also report per-language results (hy 21/25, ru 20/25, en 20/25) and cross-language agreement (23/25 vignettes get the same priority in all three).

**"97% urgent sensitivity hides P1→P2 errors, doesn't it?"**
Yes. 35/36 counts a P1 predicted as P2 as a hit. The report's routing table shows what each error does. P1→P2 (3 inputs) keeps the interception but sends a HIGH instead of a CRITICAL alert. Only 1 input loses the interception (Russian infant-age phrasing). → `evaluation.md` §3

**"Who labelled the data?"**
We did (both authors), using MTS/ESI reasoning. It is the main threat to validity and is stated in the report. The fix is independent clinician labels plus Cohen's κ between raters.

**"Why weighted kappa?"**
Triage levels are ordinal: calling a P1 a P2 is less wrong than calling it a P5. Linear weighting reflects that.

**"What are the remaining errors?"**
`docs/evaluation.md` lists all 14:
* "Heart attack" is given P2 where our label said P1. ESI itself puts suspected ACS at level 2, so this is a labelling disagreement.
* Back and knee pain come out P5 instead of P4, which is a debatable boundary.
* One Russian genitive age form ("ребёнка 6 недель") is not parsed.

We did not tune against these errors, on purpose.

**"The task says HuggingFace transformers. Do you use them?"**
Yes. The semantic layer runs `paraphrase-multilingual-MiniLM-L12-v2` (`make install-ml`, `TRIAGE_SEMANTIC_BACKEND=transformer`). It is tested (`tests/test_transformer.py`) and evaluated next to the default: 60/75 vs 61/75 on held-out. Its "one fewer under-triage" comes from a false match (back pain P5→P3), and it adds a false alarm on a mild rash. The no-fuzzy ablation also scores 61/75, so the lexicon does the work. The spec says "transformers **or** regex-semantic", and we implemented and measured both. The default is regex-semantic because it got one more input right (61/75 vs 60/75, a difference within noise; the no-fuzzy ablation is the variant that ties the default), is about 5× faster (about 1.3 vs 6–7 ms per call), needs no 470 MB model, and catches typos the embedding model misses. → ADR-0001, `evaluation.md` §5–6

**"Why not a neural model / BERT / an LLM?"**
There is no labelled Armenian triage data to train or validate one. Every decision must be explainable point by point, and the system must be deterministic for an audit. An embedding model is supported as an optional fallback (`TRIAGE_SEMANTIC_BACKEND=transformer`). The ablation shows that the fallback adds nothing on these corpora, and it once caused a dangerous error (it dropped a negation), which is why it now has a polarity guard. → ADR-0001, `app/nlp/semantic.py`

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
It runs in a worker thread (`asyncio.to_thread`), so the event loop keeps serving SSE streams and other requests. One assessment takes about 1.3 ms (median, warm; the first call is slower). For heavy load, a process pool or more replicas would be the next step.

**"How does it scale to several servers?"**
Three components are in-process: the event bus, the rate limiter and the dispatch queue. Each sits behind an interface, and the documented replacements are Redis pub/sub or PostgreSQL LISTEN/NOTIFY, Redis, and `SELECT … FOR UPDATE SKIP LOCKED`. → `docs/architecture.md` §8

**"Why SSE and not WebSockets?"**
Traffic is one-way, server to client. SSE is plain HTTP and reconnects automatically. Reading it with `fetch` keeps the token in a header rather than in the URL. → ADR-0004

**"Why do the tests use a temporary file instead of an in-memory database?"**
In-memory SQLite has to share one connection. When the dispatcher and a request handler used it concurrently, one session's rollback erased the other's write. We found this in testing and now test against conditions like production. → ADR-0003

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
No. Temporality marks it as past history, but only if no present-time cue appears in the same clause: "chest pain *since* last year" stays current. → `TestTemporality`

**"Is this a medical device?"**
No. Software of this kind would likely fall under medical-device regulation, but we haven't assessed a classification. This is a decision-support prototype, and every output says so.

**"What if the server crashes right after a patient is told staff were alerted?"**
The booking, its alert and both audit entries are committed in **one transaction**, and the alert is queued only after the commit. A crash before the commit leaves nothing. A crash after it leaves a `QUEUED` alert that start-up recovery dispatches. Both are tested (`TestBookingAlertAtomicity`), and the restart case was also checked on Docker + PostgreSQL. An external review of the docs found the earlier three-transaction version; it is now fixed.

## Numbers to remember

| | |
|---|---|
| Held-out agreement | 61/75 (95% CI 66.7–94.7%, vignette bootstrap); v1 32/75; keyword baseline 17/75 |
| Urgent (P1/P2) flagged | 35/36; 3 P1→P2 (still intercepted), 1 missed interception |
| Same priority in all 3 languages | 23/25 vignettes |
| Under-triage (held-out) | 11 / 75 (v1: 38) |
| Tests | 697 backend, 22 frontend, 96 browser; ~96% branch coverage; load test |
| Knowledge base | 64 SNOMED CT concepts, 62 rules, ~860 lexicon matchers, 3 languages |
| Latency | ≈ 1.3 ms median per assessment (warm, no HTTP); HuggingFace fallback ≈ 6–7 ms |
