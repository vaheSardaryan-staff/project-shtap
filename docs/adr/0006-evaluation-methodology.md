# ADR-0006: Evaluation methodology

**Context.** v1 reported 100% accuracy on the same 31 vignettes its lexicon was tuned on. On 75 newly written sentences it scored 42.7%, with 38 under-triage errors.

**Decision.**
1. Freeze a **held-out corpus** *before* changing the system, guard it with a SHA-256 test, and never use it as a pass/fail test, so there is no pressure to tune to it.
2. Tune on a separate **dev probe corpus**, written to cover failure *phenomena* (patient-named diagnoses, temporality, choking, postpartum bleeding…), not the held-out sentences. A test asserts the two do not overlap. Those phenomena came from v1's failures on the held-out set, so the held-out set influenced development indirectly (about half of its vignettes have a dev counterpart of the same phenomenon).
3. Report the safety-relevant metrics, not just accuracy: **under-triage**, **sensitivity for urgent cases**, **linearly weighted Cohen's κ** (an ordinal scale), confidence intervals (see 5), and cross-lingual invariance.
4. Compare against a **keyword baseline**, and against the engine without the semantic fallback (ablation).

5. Because each vignette appears in three languages, inputs are clustered: confidence intervals **resample whole vignettes** (cluster bootstrap) instead of using a per-input Wilson interval. The report gives the pooled count (61/75), per-language results, cross-language agreement, a confusion matrix and the **workflow consequence** of every error (e.g. P1→P2 keeps the interception but downgrades the alert; P2→P4 loses the interception).
6. Report results as **agreement with author-assigned labels**; disputed labels are discussed separately, never silently changed.

**Consequences.** + The headline number (61/75, 95% CI 66.7–94.7%) is defensible. + The ablation shows honestly that the semantic fallback contributes nothing on these corpora (it targets typos). − The v1 → v2 gain on the held-out set is optimistic, because v1's held-out failures chose the dev phenomena; a fresh held-out set is needed to measure later changes. − The two authors wrote both corpora and assigned the reference labels; there is no independent rater. This is documented as the main threat to validity, and the fix is clinician labelling with inter-rater agreement.
