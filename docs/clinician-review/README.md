# Clinician review kit

All held-out reference levels were set by the two authors; no clinician has rated them. This kit lets one or two independent physicians (A) rate the 25 held-out vignettes blind, P1–P5, and (B) review the emergency (red-flag) rules. It takes them about 40 minutes: 20 for Part A, 15 for Part B.

## Before sending

Regenerate the kit right before you send it, so that Part B lists the current rules:

```
make clinician-sheets
```

This writes `rating-sheet-en.html`, `rating-sheet-ru.html`, `rating-sheet-hy.html`, `ratings-template.csv`, `rules-template.csv` and `key.json` into this folder. The case order and codes (C01–C25) never change; only Part B follows the rule table.

## What to send

* **One sheet only**, in the language the physician will rate in (ideally the one they work in). Open it in a browser, print it on A4, or choose "Save as PDF" and send the PDF.
* Never send `key.json`, the CSV files, the repository or anything else: the key and the file names give away the diagnoses.
* Part A comes first. Part B starts on a new page, and it shows the software's rules, so the physician must not read it before finishing Part A. The safest way: hand over Part B only after Part A is returned.
* Don't discuss the cases, our levels or Shtap's answers with them before they have finished.
* With two physicians: they work separately, and ideally in the same language, because scoring runs Shtap in one language per report.

## Entering the ratings

1. Copy `ratings-template.csv` to a new file, e.g. `ratings-rater1.csv`. The part after `ratings-` becomes the rater's name in the report. Use initials or "rater1", not a full name, unless the physician has agreed to be named.
2. For each code, type the level they marked (`1`–`5` or `P1`–`P5`) and copy any comment. If they left a case blank, leave the level empty, but keep the row: all 25 codes must be there.
3. Save as CSV (UTF-8). Commas or semicolons both work.

For Part B, copy `rules-template.csv` to e.g. `rules-rater1.csv` and fill in `agree` (yes/no), `suggested_floor` (the level they wrote, if any) and `comment`. Part B is not scored automatically: read it and discuss each disagreement.

## Scoring

```
make clinician-score RATINGS=docs/clinician-review/ratings-rater1.csv LANG=hy
make clinician-score RATINGS="docs/clinician-review/ratings-rater1.csv docs/clinician-review/ratings-rater2.csv" LANG=ru
```

or directly:

```
.venv/bin/python -m scripts.clinician_review score ratings-rater1.csv [ratings-rater2.csv] --lang hy --out docs/clinician-review/results.md
```

`LANG` (or `--lang`) is the language of the sheet they rated; without it, English. The command prints a summary and writes `results.md`. For each physician it shows exact agreement and linear-weighted kappa (with a 95% bootstrap interval) against our labels and against Shtap's current output, the cases where Shtap is less urgent than the physician (under-triage), and the cases where the physician and we differ by two or more levels. With two files it adds the inter-rater agreement. A file with a missing code, an unknown code or a level outside 1–5 is refused with a message saying what to fix.

Do not edit `tests/data/heldout_cases.yaml` because of the results: it is frozen. Report the disagreements instead.
