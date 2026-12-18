"""Real patients' own words: the RepVig benchmark (45 Reddit r/AskDocs posts, physicians' triage levels).

    python -m scripts.repvig fetch       # archived posts → data/repvig/ (git-ignored), checked by SHA-256
    python -m scripts.repvig run --out docs/repvig-benchmark.md

Kopka et al. sampled 45 posts in which people asked r/AskDocs about their symptoms (16-29 June 2023), and two
licensed physicians assigned each a triage level independently, then agreed (Sci Rep 2024;14:30614, CC BY 4.0).
The supplement lists every post's link and its level. The posts belong to their authors, so this repository
stores only the links, the levels and a SHA-256 of each text; `fetch` downloads the June 2023 Internet Archive
copy of each post, the same weeks the physicians read it, and refuses a text whose hash differs.

The protocol is frozen in tests/data/external_repvig45.yaml before the first run: input = title + body as
posted, plus age and sex in the booking form when the post states them in the usual "28F" / "M30" form;
P1-P2 → emergency, P3-P4 → non-emergency care, P5 → self-care; "1-day urgent" counts as non-emergency, as in
the paper. The report lists case numbers, levels and finding codes, never the posts themselves.
"""
from __future__ import annotations

import argparse
import hashlib
import math
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

import yaml

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "tests" / "data" / "external_repvig45.yaml"
TEXT_DIR = ROOT / "data" / "repvig"
ARCHIVE = "https://web.archive.org/web/{ts}id_/{url}"
USER_AGENT = "academic-triage-benchmark/1.0"
LEVELS = ("emergency", "non_emergency", "self_care")
LABEL = {"emergency": "Emergency", "non_emergency": "Non-emergency", "self_care": "Self-care"}
MAPPING = {1: "emergency", 2: "emergency", 3: "non_emergency", 4: "non_emergency", 5: "self_care"}
GOLD3 = {"Emergency": "emergency", "1-Day-Urgent": "non_emergency", "Non-Emergency": "non_emergency",
         "Self-care": "self_care"}
# The first run (blind), kept as the result to quote. Commit d2a9047 with the fourth-review changes uncommitted
# (subset 2.5, lexicon 2.7.0, rules r8), 2026-12-17.
BLIND = {"right": 18, "n": 44, "emergency": (2, 2), "non_emergency": (12, 29), "self_care": (4, 13),
         "over": 11, "under": 15, "versions": "subset 2.5 · lexicon 2.7.0 · rules r8", "date": "2026-12-17"}
# "28F", "(21f)", "F21", "M 30", "29 male": the way r/AskDocs posters state age and sex. Not "I'm 21" (the
# apostrophe) or "5'10" (a height). Frozen with the protocol.
AGE_SEX = re.compile(r"(?<![\w.'’])(?:(\d{1,2})\s?(female|male|[mf])|(female|male|[mf])\s?(\d{1,2}))(?![\w.'’])",
                     re.IGNORECASE)


# ---------------------------------------------------------------------------------------------- the posts
class _PostParser(HTMLParser):
    """Title (the post element's attribute) and body (the element in slot "text-body") of a 2023 Reddit page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.paragraphs: List[str] = []
        self._depth = 0          # > 0 while inside the body element
        self._buf: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        a = dict(attrs)
        if tag == "shreddit-post" and not self.title:
            self.title = (a.get("post-title") or "").strip()
        if self._depth:
            self._depth += 1
            if tag in ("p", "li", "br"):
                self._flush()
        elif a.get("slot") == "text-body":
            self._depth = 1

    def handle_endtag(self, tag: str) -> None:
        if self._depth:
            if tag in ("p", "li"):
                self._flush()
            self._depth -= 1
            if not self._depth:
                self._flush()

    def handle_data(self, data: str) -> None:
        if self._depth:
            self._buf.append(data)

    def _flush(self) -> None:
        text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
        if text:
            self.paragraphs.append(text)
        self._buf = []


def post_text(html: str) -> str:
    p = _PostParser()
    p.feed(html)
    if not p.title:
        raise ValueError("no post title found")
    return "\n\n".join([p.title, *p.paragraphs])


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def age_sex(text: str) -> Tuple[Optional[int], Optional[str]]:
    m = AGE_SEX.search(text)
    if not m:
        return None, None
    age = int(m.group(1) or m.group(4))
    sex = (m.group(2) or m.group(3)).lower()
    return (age if 1 <= age <= 99 else None), ("female" if sex.startswith("f") else "male")


def load() -> Tuple[dict, List[dict]]:
    data = yaml.safe_load(DATA_FILE.read_text(encoding="utf-8"))
    return data, data["cases"]


def text_path(case: dict) -> Path:
    return TEXT_DIR / f"case{case['case']:02d}.txt"


def fetch(cases: Sequence[dict], pause: float = 1.5) -> int:
    (TEXT_DIR / "raw").mkdir(parents=True, exist_ok=True)
    bad = 0
    for c in cases:
        if c.get("unavailable"):
            print(f"case {c['case']:2d}: unavailable ({c['unavailable']})")
            continue
        raw = TEXT_DIR / "raw" / f"case{c['case']:02d}.html"
        if not raw.exists():
            req = urllib.request.Request(ARCHIVE.format(ts=c["archived"], url=c["url"]),
                                         headers={"User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    raw.write_bytes(r.read())
            except urllib.error.HTTPError as exc:
                print(f"case {c['case']:2d}: archive returned HTTP {exc.code}")
                bad += 1
                continue
            time.sleep(pause)
        text = post_text(raw.read_text(encoding="utf-8", errors="replace"))
        text_path(c).write_text(text, encoding="utf-8")
        want = c.get("sha256")
        ok = want is None or sha256(text) == want
        bad += not ok
        print(f"case {c['case']:2d}: {len(text):5d} chars {'ok' if ok else 'HASH MISMATCH'}")
    return bad


# ---------------------------------------------------------------------------------------------- the run
@dataclass
class Outcome:
    case: int
    cluster: str
    gold4: str
    gold: str
    level: int
    pred: str
    action: str
    findings: Tuple[str, ...]
    words: int


def run_cases(cases: Sequence[dict]):
    from app.core.config import Settings
    from app.domain.triage import PatientInfo, TriageInput
    from app.engine.triage_service import TriageService
    from app.knowledge import get_knowledge_base
    from app.orchestration.router import PriorityRouter

    kb = get_knowledge_base()
    svc = TriageService(kb, Settings(env="test"))
    router = PriorityRouter()
    out: List[Outcome] = []
    for c in cases:
        text = text_path(c).read_text(encoding="utf-8")
        if sha256(text) != c["sha256"]:
            raise SystemExit(f"case {c['case']}: text differs from the frozen hash; run `fetch` again")
        a = svc.assess(TriageInput(text=text, patient=PatientInfo(age_years=c.get("age"), sex=c.get("sex"))))
        decision = router.decide(a)
        out.append(Outcome(c["case"], c["cluster"], c["gold"], GOLD3[c["gold"]], a.priority.level,
                           MAPPING[a.priority.level], decision.action.value,
                           tuple(sorted({f.key for f in a.findings})), len(text.split())))
    return out, kb


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> Tuple[float, float]:
    """Exact binomial interval, by bisection on the binomial CDF (no SciPy needed)."""
    def cdf(x: int, p: float) -> float:
        return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(x + 1))

    def solve(f, lo=0.0, hi=1.0) -> float:
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) else (lo, mid)
        return (lo + hi) / 2

    lower = 0.0 if k == 0 else solve(lambda p: 1 - cdf(k - 1, p) < alpha / 2)
    upper = 1.0 if k == n else solve(lambda p: cdf(k, p) > alpha / 2)
    return lower, upper


def pct(k: int, n: int) -> str:
    return f"{k}/{n} ({100 * k / n:.1f}%)" if n else "—"


def report(data: dict, out: List[Outcome], kb, blind: bool) -> str:
    n = len(out)
    right = sum(o.pred == o.gold for o in out)
    lo, hi = clopper_pearson(right, n)
    by_gold = {lv: [o for o in out if o.gold == lv] for lv in LEVELS}
    order = {"emergency": 0, "non_emergency": 1, "self_care": 2}
    over = sum(order[o.pred] < order[o.gold] for o in out)
    under = sum(order[o.pred] > order[o.gold] for o in out)
    errors = over + under
    comp = data["comparators"]
    versions = f"ontology `{kb.ontology.version}` · lexicon `{kb.lexicon.version}` · rules `{kb.rules.version}`"
    status = ("**Blind run**: the first run on this set, under the protocol frozen in the data file." if blind else
              "Not blind: the engine has been changed since the first run on this set (see the blind result below).")
    b_lo, b_hi = clopper_pearson(BLIND["right"], BLIND["n"])
    emerg_ok = sum(o.level <= 2 for o in by_gold["emergency"])
    gold_line = (f"emergency {len(by_gold['emergency'])}, non-emergency {len(by_gold['non_emergency'])} (of which "
                 f"1-day urgent {sum(o.gold4 == '1-Day-Urgent' for o in out)}), self-care {len(by_gold['self_care'])}")
    lines = [
        "# RepVig benchmark: real patients' own words",
        "",
        "Generated by `python -m scripts.repvig run`. Do not edit by hand.",
        "",
        f"* Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC.",
        f"* Knowledge base: {versions}",
        f"* Data: `{DATA_FILE.relative_to(ROOT)}` (`{data['version']}`); texts fetched by "
        "`python -m scripts.repvig fetch` and checked against their frozen SHA-256.",
        f"* {status}",
        "",
        "## What this set is",
        "",
        "45 posts in which people described their own symptoms on Reddit r/AskDocs (June 2023), sampled by "
        "Kopka et al. to represent what people actually ask, with a triage level set by two licensed "
        "physicians independently and agreed by discussion [Kopka 2024]. Nobody in this project wrote or "
        "labelled them. They are long, informal and often anxious; the median post here has "
        f"{sorted(o.words for o in out)[n // 2]} words. English only: the posts are their authors' and are not "
        "redistributed or translated.",
        "",
        "## Result",
        "",
        f"**Blind run: {pct(BLIND['right'], BLIND['n'])}** (exact 95% CI {100 * b_lo:.1f}–{100 * b_hi:.1f}%). "
        + ("" if blind else f"This run, after fixes and therefore not blind: {pct(right, n)} (exact 95% CI "
           f"{100 * lo:.1f}–{100 * hi:.1f}%). The blind figure is the one to quote."),
        "",
        "| System | Average accuracy | Emergency | Non-emergency | Self-care |",
        "|---|---:|---:|---:|---:|",
        f"| **Shtap, blind run** ({BLIND['date']}, {BLIND['versions']}) | "
        f"**{100 * BLIND['right'] / BLIND['n']:.1f}%** | "
        + " | ".join(pct(*BLIND[lv]) for lv in LEVELS) + " |",
    ]
    if not blind:
        lines.append(f"| Shtap, this run (after fixing what the blind run found; not blind) | {100 * right / n:.1f}% | "
                     + " | ".join(pct(sum(o.pred == o.gold for o in by_gold[lv]), len(by_gold[lv])) for lv in LEVELS)
                     + " |")
    for c in comp:
        lines.append(f"| {c['who']} | {c['average']:.1f}% | {c['emergency']:.1f}% | {c['non_emergency']:.1f}% | "
                     f"{c['self_care']:.1f}% |")
    lines += [
        "",
        "Comparators: the paper's own figures on the same 45 posts (Tables 4, 5, 7). Their *average accuracy* is the "
        "mean over participants, apps or models (each layperson rated 20 of the 45); Shtap's is over all 45. The paper "
        "gives no confidence intervals.",
        "",
        "| | |",
        "|---|---:|",
        f"| Gold levels (physicians) | {gold_line} |",
        f"| Errors: more urgent than the physicians / less urgent | {over} / {under}"
        + ("" if blind else f" (blind run: {BLIND['over']} / {BLIND['under']})") + " |",
        f"| Inclination to over-triage (over-triage errors among all errors, as in the paper) | "
        f"{pct(over, errors) if errors else '—'} |",
        f"| Emergencies intercepted (P1-P2) | {pct(emerg_ok, len(by_gold['emergency']))} |",
        "",
        "Comparators' inclination to over-triage on this set: laypeople 74.6%, LLMs 86.5% (paper, Tables 4 and 7).",
        "",
        "## Confusion (rows = physicians)",
        "",
        "| Physicians \\ Shtap | Emergency | Non-emergency | Self-care |",
        "|---|---:|---:|---:|",
    ]
    for g in LEVELS:
        cnt = Counter(o.pred for o in by_gold[g])
        lines.append(f"| {LABEL[g]} | " + " | ".join(str(cnt[p]) for p in LEVELS) + " |")
    lines += [
        "",
        "## What happened to each booking",
        "",
        "| Router action | Inputs |",
        "|---|---:|",
    ]
    for action, k in Counter(o.action for o in out).most_common():
        lines.append(f"| `{action}` | {k} |")
    lines += [
        "",
        "## Every case",
        "",
        "Post texts are not reproduced; follow the link in the data file.",
        "",
        "| Case | Symptom cluster | Physicians | Shtap | Agrees | Findings |",
        "|---:|---|---|---|:---:|---|",
    ]
    for o in out:
        lines.append(f"| {o.case} | {o.cluster} | {o.gold4} | P{o.level} → {LABEL[o.pred]} | "
                     f"{'✓' if o.pred == o.gold else '✗'} | {', '.join(o.findings) or '—'} |")
    lines += [
        "",
        "## Reading the result",
        "",
        "* 45 posts give wide intervals, and only 2 are emergencies, so this set says much about over-triage and "
        "little about missed emergencies; the Semigran set (`docs/external-benchmark.md`) covers emergencies.",
        "* P5 stands in for self-care: Shtap books every patient, so its least urgent booking is the closest outcome.",
        "* The posts are raw: the paper's authors corrected typos and units before showing them to participants; "
        "this run uses the archived posts as written.",
        "* Case 38 is excluded: the Internet Archive lists its June 2023 copy but cannot serve it. It was dropped "
        "before the first run, and its physicians' level was non-emergency.",
        "* Requests with no recognised symptom are held for a nurse rather than booked (`NURSE_REVIEW`); the "
        "mapping still scores them as self-care.",
        "",
        "Kopka M, Napierala H, Privoznik M, Sapunova D, Zhang S, Feufel MA. The RepVig framework for designing "
        "use-case specific representative vignettes and evaluating triage accuracy of laypeople and symptom "
        "assessment applications. *Sci Rep* 2024;14:30614. doi:10.1038/s41598-024-83844-z (CC BY 4.0).",
        "",
    ]
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fetch")
    r = sub.add_parser("run")
    r.add_argument("--out")
    r.add_argument("--not-blind", action="store_true", help="label the report as not blind (after fixes)")
    a = ap.parse_args(argv)
    data, cases = load()
    if a.cmd == "fetch":
        return 1 if fetch(cases) else 0
    cases = [c for c in cases if not c.get("unavailable")]
    missing = [c["case"] for c in cases if not text_path(c).exists()]
    if missing:
        print(f"texts missing for cases {missing}: run `python -m scripts.repvig fetch` first", file=sys.stderr)
        return 2
    out, kb = run_cases(cases)
    md = report(data, out, kb, blind=not a.not_blind)
    if a.out:
        Path(a.out).write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
