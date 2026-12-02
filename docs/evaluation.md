# Evaluation report

Knowledge base: `{'ontology': '2026-11-snomed-triage-subset-1.0', 'lexicon': '1.0.0', 'rules': '2026.11-r1'}` · semantic backend: `charngram`

| Language | Cases | Level accuracy | Under-triage | Over-triage | Concept recall |
|---|---:|---:|---:|---:|---:|
| hy | 31 | 100.0% | 0 | 0 | 100.0% |
| ru | 31 | 100.0% | 0 | 0 | 100.0% |
| en | 31 | 100.0% | 0 | 0 | 100.0% |

* Cross-lingual invariance (same level in hy/ru/en): **31/31**
* False positives on administrative messages: **0/6**
* Scenarios specified as *at least* a level (`level_at_most`) count as correct when classified more urgently; they appear off-diagonal in the matrix below.
* Latency per assessment: p50 **1.51 ms**, p95 **4.64 ms**

## Confusion matrix (rows = expected, columns = predicted)

| expected \ predicted | P1 | P2 | P3 | P4 | P5 |
|---|---:|---:|---:|---:|---:|
| P1 | 24 | 0 | 0 | 0 | 0 |
| P2 | 0 | 33 | 0 | 0 | 0 |
| P3 | 0 | 3 | 9 | 0 | 0 |
| P4 | 0 | 0 | 0 | 9 | 0 |
| P5 | 0 | 0 | 0 | 0 | 15 |
