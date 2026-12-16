"""Evaluate the triage engine against author-assigned reference levels; write a Markdown report.

    python -m scripts.evaluate                          # report to stdout
    python -m scripts.evaluate --out docs/evaluation.md
    python -m scripts.evaluate --no-transformer         # skip the HuggingFace comparison

Corpora:
  * development: cross_lingual_cases.yaml + dev_probe_cases.yaml (used while building the system)
  * held-out:    heldout_cases.yaml (frozen before v2, checksum-guarded; its sentences were never used for
                 tuning, but v1's failures on it shaped which phenomena the development corpus covers)

Each vignette appears in three languages, so the three inputs are NOT independent.
Confidence intervals therefore resample whole vignettes (cluster bootstrap).
"""
from __future__ import annotations

import argparse
import os
import platform
import random
import re
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import Settings  # noqa: E402
from app.domain.booking import RouteAction  # noqa: E402
from app.domain.triage import Assessment, PatientInfo, TriageInput  # noqa: E402
from app.engine.triage_service import TriageService  # noqa: E402
from app.knowledge import KnowledgeBase, get_knowledge_base  # noqa: E402
from app.nlp.normalizer import normalize  # noqa: E402
from app.orchestration.router import ROUTING_POLICY, PriorityRouter  # noqa: E402

LANGS = ("hy", "ru", "en")
DATA = ROOT / "tests" / "data"
BOOTSTRAP_ROUNDS = 10_000
SEED = 2026

# Reference labels are kept exactly as frozen; these are discussed separately, never relabelled.
DISPUTED = {
    "ho_mi_self_report": "Labelled P1; ESI v4 places suspected acute coronary syndrome at level 2, "
                         "which is what the engine outputs.",
    "ho_low_back_pain": "P4 vs P5 for subacute back pain without red flags is a judgement call.",
    "ho_knee_pain": "P4 vs P5 for a week of knee pain after exercise is a judgement call.",
}


@dataclass
class Case:
    scenario: str
    lang: str
    expected: int
    at_least: bool
    text: str
    patient: PatientInfo


@dataclass
class Outcome:
    case: Case
    level: int
    action: RouteAction
    ms: float

    @property
    def correct(self) -> bool:
        return self.level == self.case.expected or (self.case.at_least and self.level <= self.case.expected)

    @property
    def under(self) -> bool:
        return not self.correct and self.level > self.case.expected

    @property
    def over(self) -> bool:
        return not self.correct and self.level < self.case.expected


def load_cases(paths: Sequence[Path]) -> List[Case]:
    cases = []
    for path in paths:
        for sc in yaml.safe_load(path.read_text(encoding="utf-8"))["scenarios"]:
            p = dict(sc.get("patient", {}))
            p["comorbidities"] = tuple(p.get("comorbidities", ()))
            for lang in LANGS:
                cases.append(Case(sc["id"], lang, sc.get("level", sc.get("level_at_most")),
                                  "level_at_most" in sc, sc["texts"][lang], PatientInfo(**p)))
    return cases


class KeywordBaseline:
    """Naive comparison: substring keywords, no negation, no context, no rules."""

    def __init__(self, kb: KnowledgeBase):
        self.kb = kb
        self.keywords: List[Tuple[str, str]] = []
        for c in kb.ontology.concepts:
            words = {c.term(lang).lower() for lang in LANGS}
            words |= {e.lower() for per_lang in kb.lexicon.exemplars[c.key].values() for e in per_lang}
            self.keywords += [(normalize(w), c.key) for w in words if len(w) >= 3]

    def level(self, text: str) -> int:
        t = normalize(text)
        weights = [self.kb.rules.concept_weights[key] for kw, key in self.keywords
                   if re.search(rf"(?<!\w){re.escape(kw)}", t)]
        return self.kb.rules.level_for_score(max(weights, default=0)).level


Runner = Callable[[Case], Tuple[int, RouteAction, float]]


def engine_runner(svc: TriageService) -> Runner:
    router = PriorityRouter()

    def run(c: Case) -> Tuple[int, RouteAction, float]:
        t0 = time.perf_counter()
        a: Assessment = svc.assess(TriageInput(c.text, None, c.patient))
        ms = (time.perf_counter() - t0) * 1000
        return a.priority.level, router.decide(a).action, ms
    return run


def baseline_runner(b: KeywordBaseline) -> Runner:
    def run(c: Case) -> Tuple[int, RouteAction, float]:
        t0 = time.perf_counter()
        level = b.level(c.text)
        return level, ROUTING_POLICY[level][0], (time.perf_counter() - t0) * 1000
    return run


def evaluate(run: Runner, cases: Sequence[Case]) -> List[Outcome]:
    return [Outcome(c, *run(c)) for c in cases]


# --------------------------------------------------------------------------- statistics
def by_vignette(outcomes: Sequence[Outcome]) -> Dict[str, List[Outcome]]:
    groups: Dict[str, List[Outcome]] = defaultdict(list)
    for o in outcomes:
        groups[o.case.scenario].append(o)
    return groups


def cluster_ci(outcomes: Sequence[Outcome], metric: Callable[[Sequence[Outcome]], Optional[float]],
               rounds: int = BOOTSTRAP_ROUNDS) -> Tuple[float, float]:
    """95% percentile CI, resampling whole vignettes (all three languages together).

    When every resample gives the same value (0% or 100%) the bootstrap interval collapses to a point, so
    the exact Clopper–Pearson interval on the vignettes the metric counts is used instead (e.g. 36/36
    urgent inputs from 12 vignettes: 73.5%–100%, not "100%–100%").
    """
    groups = list(by_vignette(outcomes).values())
    rng = random.Random(SEED)
    values = []
    for _ in range(rounds):
        sample = [o for g in rng.choices(groups, k=len(groups)) for o in g]
        v = metric(sample)
        if v is not None:
            values.append(v)
    values.sort()
    lo, hi = values[int(0.025 * len(values))], values[int(0.975 * len(values)) - 1]
    if lo == hi:
        n = sum(1 for g in groups if metric(g) is not None)
        lo, hi = (0.025 ** (1 / n), 1.0) if lo == 1.0 else (0.0, 1 - 0.025 ** (1 / n))
    return lo, hi


def accuracy(o: Sequence[Outcome]) -> Optional[float]:
    return sum(x.correct for x in o) / len(o) if o else None


def under_rate(o: Sequence[Outcome]) -> Optional[float]:
    return sum(x.under for x in o) / len(o) if o else None


def urgent_sensitivity(o: Sequence[Outcome]) -> Optional[float]:
    urgent = [x for x in o if x.case.expected <= 2]
    return sum(x.level <= 2 for x in urgent) / len(urgent) if urgent else None


def p1_sensitivity(o: Sequence[Outcome]) -> Optional[float]:
    """Reference-P1 inputs predicted exactly P1 (an ambulance, not a call-back)."""
    p1 = [x for x in o if x.case.expected == 1]
    return sum(x.level == 1 for x in p1) / len(p1) if p1 else None


def weighted_kappa(outcomes: Sequence[Outcome], k: int = 5) -> float:
    pairs = [(o.case.expected, o.level) for o in outcomes]
    n = len(pairs)
    obs = [[0.0] * k for _ in range(k)]
    for e, p in pairs:
        obs[e - 1][p - 1] += 1
    row = [sum(r) for r in obs]
    col = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    w = [[abs(i - j) / (k - 1) for j in range(k)] for i in range(k)]
    observed = sum(w[i][j] * obs[i][j] for i in range(k) for j in range(k)) / n
    expected = sum(w[i][j] * row[i] * col[j] for i in range(k) for j in range(k)) / (n * n)
    return 1 - observed / expected if expected else 1.0


def frac(k: int, n: int) -> str:
    return f"{k}/{n} ({k / n:.1%})" if n else "n/a"


# --------------------------------------------------------------------------- report sections
def summary_table(systems: Dict[str, List[Outcome]]) -> List[str]:
    lines = ["| System | Agrees | 95% CI (vignette bootstrap) | Under-triaged | Over-triaged | "
             "Urgent sensitivity (P1–P2) | Weighted κ |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for name, o in systems.items():
        lo, hi = cluster_ci(o, accuracy)
        urgent = [x for x in o if x.case.expected <= 2]
        hit = sum(x.level <= 2 for x in urgent)
        lines.append(f"| {name} | {frac(sum(x.correct for x in o), len(o))} | {lo:.1%}–{hi:.1%} | "
                     f"{sum(x.under for x in o)} | {sum(x.over for x in o)} | {frac(hit, len(urgent))} | "
                     f"{weighted_kappa(o):.2f} |")
    return lines


def language_table(o: Sequence[Outcome]) -> List[str]:
    lines = ["| Language | Agrees | Under-triaged | Over-triaged |", "|---|---:|---:|---:|"]
    for lang in LANGS:
        sub = [x for x in o if x.case.lang == lang]
        lines.append(f"| {lang} | {frac(sum(x.correct for x in sub), len(sub))} | "
                     f"{sum(x.under for x in sub)} | {sum(x.over for x in sub)} |")
    groups = by_vignette(o)
    same = sum(len({x.level for x in g}) == 1 for g in groups.values())
    all_ok = sum(all(x.correct for x in g) for g in groups.values())
    differ = [k for k, g in groups.items() if len({x.level for x in g}) > 1]
    return lines + ["",
                    f"* Vignettes with the **same** priority in all three languages: **{same}/{len(groups)}**"
                    + (f" (differ: {', '.join(f'`{d}`' for d in differ)})" if differ else ""),
                    f"* Vignettes that **agree with the reference** in all three languages: **{all_ok}/{len(groups)}**"]


def confusion(o: Sequence[Outcome]) -> List[str]:
    m = Counter((x.case.expected, x.level) for x in o)
    lines = ["| reference \\ predicted | P1 | P2 | P3 | P4 | P5 | total |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for e in range(1, 6):
        row = [m[(e, p)] for p in range(1, 6)]
        cells = [f"**{v}**" if p == e else str(v) for p, v in enumerate(row, 1)]
        lines.append(f"| **P{e}** | " + " | ".join(cells) + f" | {sum(row)} |")
    return lines


ACTION_SHORT = {
    RouteAction.EMERGENCY_INTERCEPT: "intercept + CRITICAL alert",
    RouteAction.CLINICIAN_CALLBACK: "intercept + HIGH call-back",
    RouteAction.NURSE_REVIEW: "hold for nurse review",
    RouteAction.FAST_TRACK: "same-day slot + staff notice",
    RouteAction.STANDARD_BOOKING: "standard slot",
    RouteAction.ROUTINE_BOOKING: "routine slot",
}

CONSEQUENCES = (
    "agrees with reference",
    "P1→P2: booking still intercepted; alert HIGH instead of CRITICAL",
    "P1/P2→P3–P5: booking NOT intercepted (urgent case receives a slot)",
    "P3→P4/P5: no same-day slot, no staff notice",
    "P4→P5: lower-urgency slot implied (see the actual actions below)",
    "P3–P5→P1/P2: booking intercepted and staff alerted unnecessarily",
    "other over-triage: earlier slot than needed",
)


def consequence(x: Outcome) -> str:
    e, p = x.case.expected, x.level
    if x.correct:
        return CONSEQUENCES[0]
    if e == 1 and p == 2:
        return CONSEQUENCES[1]
    if e <= 2 < p:
        return CONSEQUENCES[2]
    if e == 3 and p >= 4:
        return CONSEQUENCES[3]
    if e == 4 and p == 5:
        return CONSEQUENCES[4]
    if p <= 2 < e:
        return CONSEQUENCES[5]
    return CONSEQUENCES[6]


def routing_consequences(o: Sequence[Outcome]) -> List[str]:
    counts = Counter(consequence(x) for x in o)
    lines = ["Disagreements grouped by predicted level. This shows what each predicted level *implies*; "
             "the router's **actual** actions, including nurse-review holds, are in the next table.", "",
             "| Predicted-level disagreement | Inputs |", "|---|---:|"]
    lines += [f"| {k} | {counts.get(k, 0)} |" for k in CONSEQUENCES]
    diff = [x for x in o if ROUTING_POLICY[x.case.expected][0] != x.action]
    groups: Dict[Tuple[RouteAction, RouteAction], List[Outcome]] = defaultdict(list)
    for x in diff:
        groups[(ROUTING_POLICY[x.case.expected][0], x.action)].append(x)
    lines += ["", f"**What actually happened to the bookings:** {len(o) - len(diff)}/{len(o)} inputs received exactly "
                  "the action their reference level implies. Every other input, by the router's real action:", "",
              "| reference implies → router actually did | Inputs | Vignettes |", "|---|---:|---|"]
    for (a, b), xs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        vig: Dict[str, List[str]] = defaultdict(list)
        for x in xs:
            vig[x.case.scenario].append(x.case.lang)
        names = "; ".join(f"`{k}` ({', '.join(v)})" for k, v in vig.items())
        lines.append(f"| {ACTION_SHORT[a]} → {ACTION_SHORT[b]} | {len(xs)} | {names} |")
    return lines


def error_list(o: Sequence[Outcome]) -> List[str]:
    lines = ["| Vignette | Lang | Reference | Predicted | Action taken | Input |", "|---|---|---:|---:|---|---|"]
    for x in o:
        if not x.correct:
            mark = " †" if x.case.scenario in DISPUTED else ""
            lines.append(f"| `{x.case.scenario}`{mark} | {x.case.lang} | P{x.case.expected} | P{x.level} | "
                         f"{ACTION_SHORT[x.action]} | {x.case.text} |")
    return lines


def backend_diff(systems: Dict[str, List[Outcome]]) -> List[str]:
    names = [n for n in systems if n != "Keyword baseline"]
    lines = ["| Vignette | Lang | Reference | " + " | ".join(names) + " |",
             "|---|---|---:|" + "---:|" * len(names)]
    rows = 0
    for i, base in enumerate(systems[names[0]]):
        levels = [systems[n][i].level for n in names]
        if len(set(levels)) > 1:
            rows += 1
            cells = [f"P{lv}{' ✓' if systems[n][i].correct else ''}" for n, lv in zip(names, levels, strict=True)]
            lines.append(f"| `{base.case.scenario}` | {base.case.lang} | P{base.case.expected} | "
                         + " | ".join(cells) + " |")
    if rows == 0:
        lines.append("| *(no input where the variants disagree)* | | |" + " |" * len(names))
    return lines


def runtime_table(systems: Dict[str, List[Outcome]], setup: Dict[str, str]) -> List[str]:
    lines = ["| System | p50 per input | p95 per input | Setup |", "|---|---:|---:|---|"]
    for name, o in systems.items():
        ms = sorted(x.ms for x in o)
        lines.append(f"| {name} | {statistics.median(ms):.2f} ms | {ms[int(0.95 * len(ms)) - 1]:.2f} ms | "
                     f"{setup.get(name, '')} |")
    return lines


def environment() -> List[str]:
    def run(*cmd: str) -> str:
        try:
            return subprocess.run(list(cmd), cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return ""
    commit = run("git", "rev-parse", "--short", "HEAD") or "unknown"
    # Only files that can change the numbers count; documentation edits do not unpin the commit.
    dirty = bool(run("git", "status", "--porcelain", "--", "app", "scripts", "tests/data",
                     "pyproject.toml", "requirements.txt", "requirements-ml.txt"))
    cpu = (run("sysctl", "-n", "machdep.cpu.brand_string") if sys.platform == "darwin" else "") \
        or platform.processor() or platform.machine()
    return [
        f"* Code: commit `{commit}`" + (" **with uncommitted changes**: re-run `make evaluate` after committing "
                                        "to pin the exact version" if dirty else ""),
        f"* Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · Python {platform.python_version()} · "
        f"{platform.system()} {platform.machine()} · {cpu} · {os.cpu_count()} logical cores",
        "* Timings (§6) are per triage call only: single process, single thread, warm, no HTTP and no database. "
        "HTTP throughput and alert-delivery time are measured separately by `scripts/load_test.py`.",
    ]


# --------------------------------------------------------------------------- main
def romanized_section(svc: TriageService) -> List[str]:
    """Armenian / Russian typed in Latin letters, compared with the native-script original of each vignette."""
    scenarios = {sc["id"]: sc for name in ("cross_lingual_cases.yaml", "dev_probe_cases.yaml")
                 for sc in yaml.safe_load((DATA / name).read_text(encoding="utf-8"))["scenarios"]}
    cases = yaml.safe_load((DATA / "romanized_cases.yaml").read_text(encoding="utf-8"))["cases"]
    n = lang_ok = level_ok = 0
    misses: List[str] = []
    for case in cases:
        sc = scenarios[case["mirrors"]]
        patient = PatientInfo(**{k: tuple(v) if isinstance(v, list) else v for k, v in sc.get("patient", {}).items()})
        for lang in ("hy", "ru"):
            native = svc.assess(TriageInput(sc["texts"][lang], patient=patient))
            latin = svc.assess(TriageInput(case[lang], patient=patient))
            n += 1
            lang_ok += latin.language.detected == lang
            level_ok += latin.priority.level == native.priority.level
            if latin.language.detected != lang or latin.priority.level != native.priority.level:
                misses.append(f"* `{case['mirrors']}` ({lang}): \"{case[lang]}\" read as {latin.language.detected}, "
                              f"P{latin.priority.level} vs P{native.priority.level} in native script")
    english = [sc["texts"]["en"] for name in ("cross_lingual_cases.yaml", "dev_probe_cases.yaml", "heldout_cases.yaml")
               for sc in yaml.safe_load((DATA / name).read_text(encoding="utf-8"))["scenarios"]]
    en_ok = sum(svc.assess(TriageInput(t)).language.detected == "en" for t in english)
    return [
        "### Romanized input (Armenian and Russian typed in Latin letters)", "",
        f"`tests/data/romanized_cases.yaml`: {len(cases)} development vignettes × 2 languages = {n} inputs, "
        "each compared with the native-script original. Written while building `app/nlp/romanized.py`, "
        "so this is fit, not generalisation.", "",
        "| Check | Result |", "|---|---:|",
        f"| Read in the right language | {frac(lang_ok, n)} |",
        f"| Same priority as the native-script original | {frac(level_ok, n)} |",
        "| English inputs still read as English (all three corpora, held-out included) | "
        f"{frac(en_ok, len(english))} |",
        "", *(misses or ["No disagreements."]),
    ]


def adversarial_section(svc: TriageService) -> List[str]:
    """Inputs from the pre-defence adversarial review (fixed in lexicon 2.1.0 / rules r3)."""
    cases = load_cases([DATA / "adversarial_cases.yaml"])
    results = [(c, svc.assess(TriageInput(c.text, patient=c.patient)).priority.level) for c in cases]
    agree = sum(level == c.expected for c, level in results)
    misses = [f"* `{c.scenario}` ({c.lang}): \"{c.text}\" P{level}, reference P{c.expected}"
              for c, level in results if level != c.expected]
    return [
        "### Adversarial regression set", "",
        f"`tests/data/adversarial_cases.yaml`: {len(cases) // len(LANGS)} vignettes × 3 = {len(cases)} inputs "
        "that two pre-defence reviews typed to break the system (stab and gunshot wounds, falls from a height, "
        "overdoses, dated postpartum bleeding, \"my heart hurts\"; then numb legs after a fall, overdoses stated "
        "as a number of tablets, snake bite, testicular pain, labour and reduced fetal movements, and a "
        "relative's heart attack mistaken for the patient's) plus look-alikes that must stay as they are. "
        "Written after seeing the failures and used to fix them, so this is fit, not generalisation.", "",
        f"* Agree with the reference: {frac(agree, len(cases))}",
        "", *(misses or ["No disagreements."]),
    ]


def swap_typo(text: str) -> Optional[str]:
    """Swap two neighbouring letters in the middle of the longest word (a hurried typing error)."""
    words = [m for m in re.finditer(r"[^\W\d_]{4,}", text)]
    if not words:
        return None
    w = max(words, key=lambda m: (len(m.group()), -m.start()))
    k = w.start() + len(w.group()) // 2 - 1
    return text[:k] + text[k + 1] + text[k] + text[k + 2:]


def typo_section(kb: KnowledgeBase, corpora: Dict[str, List[Case]]) -> List[str]:
    """Urgency after one typo, with and without the typo layer (reported only, never used for tuning)."""
    variants = {"Default engine (typo layer on)": TriageService(kb, Settings(env="test")),
                "Ablation: no typo layer": TriageService(kb, Settings(env="test", spelling=False))}
    lines = ["| Corpus | Engine | Same level | Urgency lowered | of which from P1–P2 |", "|---|---|---:|---:|---:|"]
    for corpus, cases in corpora.items():
        for name, svc in variants.items():
            same = lower = urgent_lower = n = 0
            for c in cases:
                typo = swap_typo(c.text)
                if typo is None:
                    continue
                before = svc.assess(TriageInput(c.text, patient=c.patient)).priority.level
                after = svc.assess(TriageInput(typo, patient=c.patient)).priority.level
                n += 1
                same += after == before
                lower += after > before
                urgent_lower += after > before and before <= 2
            lines.append(f"| {corpus} | {name} | {frac(same, n)} | {lower} | {urgent_lower} |")
    return [
        "## 8. Robustness to one typo", "",
        "Each input gets one typing error: the two middle letters of its longest word are swapped "
        "(\"bleeding\" → \"bledeing\", the kind of slip people make in a hurry). The typo layer "
        "(`app/nlp/spelling.py`, lexicon 2.6) corrects a word no matcher read by one swap, insertion or deletion "
        "towards a lexicon stem, and keeps the correction only if the corrected text then matches. It was designed "
        "from typing-error research and the lexicon, not from these sentences, and fires on none of the clean "
        "development inputs; this table is a measurement, not a target.", "",
        *lines, "",
    ]


# The last held-out run before any of its errors was fixed (docs/REPORT.md keeps it as the headline).
# Lexicon 2.2.0 later fixed two held-out failures, so later runs on this corpus are no longer blind.
BLIND = {"commit": "07d3fe2", "date": "2026-12-08", "agree": 61, "n": 75, "under": 11, "over": 3}
POST_HOC_FIXES = {
    "ho_neonate_fever": "ru: Russian possessive infant age («у моего ребёнка 6 недель») was not read as an age",
    "ho_child_dehydration": "en: \"isn't drinking\" was not read as reduced fluid intake",
}


def main(argv: Optional[Sequence[str]] = None) -> str:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out")
    parser.add_argument("--no-transformer", action="store_true")
    args = parser.parse_args(argv)

    kb = get_knowledge_base()
    main_name = "Default engine (regex-semantic + char-n-gram fallback)"
    systems_def: Dict[str, Runner] = {
        main_name: engine_runner(TriageService(kb, Settings(env="test"))),
        "Ablation: no fuzzy fallback": engine_runner(TriageService(kb, Settings(env="test", semantic_backend="none"))),
    }
    setup = {main_name: "pure Python; no model", "Ablation: no fuzzy fallback": "pure Python; no model",
             "Keyword baseline": "pure Python"}
    hf_name = "Engine + HuggingFace MiniLM fallback (int8 ONNX)"
    if not args.no_transformer:
        t0 = time.perf_counter()
        hf = TriageService(kb, Settings(env="test", semantic_backend="transformer"))
        load_s = time.perf_counter() - t0
        if hf.semantic_backend == "transformer":
            systems_def[hf_name] = engine_runner(hf)
            setup[hf_name] = ("needs `onnxruntime` + `tokenizers` (`make install-ml`, no PyTorch) and the int8 ONNX "
                              "export of `paraphrase-multilingual-MiniLM-L12-v2` (118 MB download on first use, or "
                              f"baked into the Docker image); start-up incl. model load {load_s:.1f} s")
    systems_def["Keyword baseline"] = baseline_runner(KeywordBaseline(kb))

    dev_cases = load_cases([DATA / "cross_lingual_cases.yaml", DATA / "dev_probe_cases.yaml"])
    ho_cases = load_cases([DATA / "heldout_cases.yaml"])
    for run in systems_def.values():        # warm-up so timings exclude first-call effects
        run(ho_cases[0])
    held = {n: evaluate(r, ho_cases) for n, r in systems_def.items()}
    dev = {n: evaluate(r, dev_cases) for n, r in systems_def.items()}
    main_ho = held[main_name]
    n_vig = len(by_vignette(main_ho))
    urgent = [x for x in main_ho if x.case.expected <= 2]

    corpus = yaml.safe_load((DATA / "cross_lingual_cases.yaml").read_text(encoding="utf-8"))
    default_svc = TriageService(kb, Settings(env="test"))
    fp = sum(bool(default_svc.assess(TriageInput(t)).findings) for t in corpus["no_findings"])
    lo_a, hi_a = cluster_ci(main_ho, accuracy)
    lo_u, hi_u = cluster_ci(main_ho, under_rate)
    lo_s, hi_s = cluster_ci(main_ho, urgent_sensitivity)
    lo_p1, hi_p1 = cluster_ci(main_ho, p1_sensitivity)
    p1_ref = [x for x in main_ho if x.case.expected == 1]
    disputed_under = sum(x.under and x.case.scenario in DISPUTED for x in main_ho)

    L: List[str] = [
        "# Evaluation report", "",
        "_Generated by `make evaluate` (`scripts/evaluate.py`). Do not edit by hand._", "",
        "**What this measures:** agreement between Shtap's priority and **reference levels assigned by the "
        "project authors** (Manchester Triage System / ESI reasoning) on short written vignettes. "
        "It is not a clinical validation. An external benchmark on 45 published, physician-labelled vignettes, "
        "with commercial apps and laypeople as comparators, is reported separately in "
        "[external-benchmark.md](external-benchmark.md).", "",
        "## Setup", "",
        "* Knowledge base: " + " · ".join(f"{k} `{v}`" for k, v in kb.versions.items()),
        f"* **Held-out corpus: {n_vig} vignettes × 3 languages = {len(main_ho)} inputs** (SHA-256 checked by a "
        "test). It never fed the similarity thresholds, but it is **not clean evidence of generalisation**: it was "
        "committed together with the v2 lexicon (commit `5fd5972`; the history before it was squashed, so git "
        "cannot show it was frozen first), and that lexicon has 16 patterns that match held-out wording no "
        "development sentence contained (\"торчит кость\", \"inhaler isn't helping\", \"going down to the groin\", "
        "\"won't stop\"; found by the third review, REPORT §6.14). Read these numbers as fit to wording the authors "
        "had seen; the generalisation figure is the external blind benchmark.",
        f"* **Blind result: {BLIND['agree']}/{BLIND['n']}** (commit `{BLIND['commit']}`, {BLIND['date']}), "
        "the last run before any held-out error was fixed. Lexicon 2.2.0 then fixed two of those errors, found here: "
        + "; ".join(f"`{k}` ({v})" for k, v in POST_HOC_FIXES.items())
        + ". This run includes those fixes, so its held-out numbers are **not blind** for those two vignettes. "
        "The fixes were tested on new development sentences, not on the held-out ones.",
        f"* Development corpus: {len(by_vignette(dev[main_name]))} vignettes × 3 = {len(dev[main_name])} inputs, "
        "used while building the lexicon and rules, so it measures fit, not generalisation.",
        "* The three language versions of one vignette are **not independent**, so every confidence interval "
        f"resamples whole vignettes ({BOOTSTRAP_ROUNDS:,} cluster-bootstrap rounds, seed {SEED}).",
        *environment(), "",
        "## 1. Held-out results", "",
        f"**Default engine: {sum(x.correct for x in main_ho)}/{len(main_ho)} inputs agree with the reference** "
        f"(95% CI {lo_a:.1%}–{hi_a:.1%}).", "",
        *summary_table(held), "",
        f"* Under-triage rate (default): {sum(x.under for x in main_ho)}/{len(main_ho)} "
        f"(95% CI {lo_u:.1%}–{hi_u:.1%}).",
        f"* Urgent sensitivity (default): {sum(x.level <= 2 for x in urgent)}/{len(urgent)} reference-P1/P2 inputs "
        f"predicted P1 or P2 (95% CI {lo_s:.1%}–{hi_s:.1%}). This counts a P1 predicted as P2 as a hit; "
        "§3 shows what such errors change in the workflow.",
        f"* **P1 sensitivity (default): {sum(x.level == 1 for x in p1_ref)}/{len(p1_ref)}** reference-P1 inputs "
        f"predicted exactly P1, i.e. told to call an ambulance (95% CI {lo_p1:.1%}–{hi_p1:.1%}).", "",
        "## 2. By language", "",
        *language_table(main_ho), "",
        "## 3. Confusion matrix and consequences for routing", "",
        "Default engine, held-out corpus, original reference labels (rows = reference):", "",
        *confusion(main_ho), "",
        *routing_consequences(main_ho), "",
        "### Every disagreement", "",
        "† = reference label discussed in §4. The labels are kept as frozen.", "",
        *error_list(main_ho), "",
        "## 4. Disputed reference labels (discussed, not changed)", "",
        *[f"* `{k}`: {v}" for k, v in DISPUTED.items()], "",
        "## 5. Backends and ablation: inputs where they disagree", "",
        "Held-out inputs on which the engine variants give different levels (✓ = agrees with the reference):", "",
        *backend_diff(held), "",
        "## 6. Runtime and setup", "",
        "All held-out and development inputs:", "",
        *runtime_table({n: held[n] + dev[n] for n in held}, setup), "",
        "## 7. Development corpus (fit, not generalisation)", "",
        *summary_table(dev), "",
        "* Some development vignettes are labelled \"P*n* or more urgent\". A more urgent prediction counts as "
        "agreement in the first column, but κ is computed on the raw levels, so it stays below 1.",
        f"* Inputs with no medical content (e.g. \"I need an appointment\"): {fp}/{len(corpus['no_findings'])} "
        "produced findings.", "",
        *romanized_section(default_svc), "",
        *adversarial_section(default_svc), "",
        *typo_section(kb, {"Held-out": ho_cases, "Development": dev_cases}),
        "## 9. Before / after on the held-out corpus", "",
        "| Version | Agrees with reference | Under-triaged | Over-triaged |", "|---|---:|---:|---:|",
        "| v1.0 (commit `dd5897b`, measured 2026-12-02 before any v2 change) | 32/75 (42.7%) | 38 | 5 |",
        f"| v2 blind (commit `{BLIND['commit']}`, {BLIND['date']}, before any held-out error was fixed) "
        f"| {frac(BLIND['agree'], BLIND['n'])} | {BLIND['under']} | {BLIND['over']} |",
        f"| current (this run; includes fixes for 2 held-out errors, so not blind) "
        f"| {frac(sum(x.correct for x in main_ho), len(main_ho))} | "
        f"{sum(x.under for x in main_ho)} | {sum(x.over for x in main_ho)} |", "",
        "## 10. How to reproduce", "",
        "```bash",
        "make install                              # once",
        "make install-ml                           # optional: HuggingFace comparison row (ONNX, no PyTorch)",
        "python -m scripts.tune --out docs/tuning.md   # similarity thresholds, development data only",
        "make evaluate                             # regenerates this file (all sections)",
        "python -m scripts.evaluate --no-transformer",
        "python -m scripts.load_test               # HTTP throughput, latency, alert-delivery time",
        "```", "",
        "v1 numbers: check out commit `dd5897b` and score `tests/data/heldout_cases.yaml` with its "
        "`TriageService` (the v1 API used `app.schemas.TriageRequest`).", "",
        "## 11. Threats to validity", "",
        "* The two project authors wrote both corpora and assigned every reference level; there is no independent "
        "rater and no inter-rater agreement. "
        "Independent clinician labelling is needed before any clinical claim.",
        f"* {n_vig} held-out vignettes give wide intervals; differences of one or two inputs between systems are "
        "within noise.",
        "* The held-out sentences shaped the lexicon (Setup): v1 was scored on them, the phenomena behind its "
        "failures shaped the development corpus, and 16 v2 patterns match held-out wording directly. The held-out "
        "figures and the v1 → v2 gain are therefore optimistic; quote the external blind benchmark for "
        "generalisation. A new held-out set written by someone outside the project would settle it.",
        f"* {disputed_under}/{sum(x.under for x in main_ho)} remaining held-out under-triages fall on the reference "
        "labels discussed in §4, and that discussion was written after the errors were seen. The labels were kept, "
        "but the pattern itself is a reason for an independent rater.",
        "* Two held-out errors were fixed after they were seen (Setup). The blind figure is the one to quote; the "
        "current figure shows the fixes work but is not evidence that they generalise.",
        "* Vignettes are short and well-formed; real messages are longer and noisier.",
        "* Romanized input (\"bolit golova\") is measured only on a development set written by the same authors "
        "(§7); there is no held-out romanized corpus, and real romanization varies more than these sentences.",
        "",
    ]
    report = "\n".join(L)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(report, encoding="utf-8")
    print(report)
    return report


if __name__ == "__main__":
    main()
