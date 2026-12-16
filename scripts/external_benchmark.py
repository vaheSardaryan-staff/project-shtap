"""External benchmark: 45 published, physician-labelled vignettes (Semigran et al. 2015), run once after freezing.

    python -m scripts.external_benchmark --out docs/external-benchmark.md
    python -m scripts.external_benchmark --no-transformer

Unlike the other corpora, these cases were written and labelled by other people:
  * vignettes and gold triage levels: Semigran et al., BMJ 2015 (45 vignettes, 15 per level);
  * lay-language English wording: Schmieding et al., JMIR 2021, Multimedia Appendix 1 (CC BY 4.0);
  * Russian and Armenian: translated for this project (see the data file's header);
  * comparators: 22 symptom checker apps tested in 2020 (Schmieding et al. 2022, Zenodo 6054093) and
    91 US laypeople (Schmieding et al. 2021, Zenodo 4454538), both CC BY 4.0.

The protocol is fixed before the first run and written into the data file: the mapping from Shtap's five levels
to the three published levels, the inputs (text + age + sex), and the metrics. The file is checksum-guarded
(tests/test_external_benchmark.py); nothing in the engine may be tuned on it.
"""
from __future__ import annotations

import argparse
import random
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import Settings  # noqa: E402
from app.domain.booking import RouteAction  # noqa: E402
from app.domain.triage import PatientInfo, TriageInput  # noqa: E402
from app.engine.triage_service import TriageService  # noqa: E402
from app.knowledge import get_knowledge_base  # noqa: E402
from app.orchestration.router import ROUTING_POLICY, PriorityRouter  # noqa: E402
from scripts.evaluate import KeywordBaseline, frac  # noqa: E402

DATA_FILE = ROOT / "tests" / "data" / "external_semigran45.yaml"
LANGS = ("en", "ru", "hy")
LEVELS = ("emergency", "non_emergency", "self_care")
LABEL = {"emergency": "Emergency", "non_emergency": "Non-emergency", "self_care": "Self-care"}
BOOTSTRAP_ROUNDS = 10_000
SEED = 2026

# Fixed before the first run (also stated in the data file). Shtap has no "stay at home" outcome: P5, a routine
# booking, is its least-care outcome and stands for self-care.
MAPPING = {1: "emergency", 2: "emergency", 3: "non_emergency", 4: "non_emergency", 5: "self_care"}

# The single blind run, before any change it prompted (frozen copy: docs/external-benchmark-blind.md).
# Fixes made afterwards (REPORT §6.11) mean later runs are not blind; these figures stay the result to quote.
BLIND = {
    "date": "2026-12-09", "versions": "ontology subset 2.1, lexicon 2.2.0, rules 2026.12-r4",
    "accuracy": (80, 135), "accuracy_ci": "47–72%", "en_accuracy": (27, 45),
    "emergency": (24, 45), "emergency_ci": "29–76%", "non_emergency": (37, 45), "self_care": (19, 45),
    "specificity": (85, 90), "no_alert": (8, 45), "consistent": (33, 45),
    "hf": {"accuracy": (81, 135), "emergency": (26, 45)}, "keyword": {"accuracy": (60, 135), "emergency": (3, 45)},
}


@dataclass(frozen=True)
class Case:
    vignette: int
    gold: str
    lang: str
    text: str
    patient: PatientInfo


@dataclass(frozen=True)
class Outcome:
    case: Case
    level: int
    action: Optional[RouteAction]
    review: bool

    @property
    def category(self) -> str:
        return MAPPING[self.level]

    @property
    def correct(self) -> bool:
        return self.category == self.case.gold


def load() -> Tuple[dict, List[Case]]:
    data = yaml.safe_load(DATA_FILE.read_text(encoding="utf-8"))
    cases = []
    for c in data["cases"]:
        patient = PatientInfo(**c["patient"])
        for lang in LANGS:
            cases.append(Case(c["vignette"], c["gold"], lang, c["texts"][lang], patient))
    return data, cases


Runner = Callable[[Case], Outcome]


def engine(svc: TriageService) -> Runner:
    router = PriorityRouter()

    def run(c: Case) -> Outcome:
        a = svc.assess(TriageInput(c.text, None, c.patient))
        return Outcome(c, a.priority.level, router.decide(a).action, a.requires_human_review)
    return run


def baseline(b: KeywordBaseline) -> Runner:
    def run(c: Case) -> Outcome:
        level = b.level(c.text)
        return Outcome(c, level, ROUTING_POLICY[level][0], False)
    return run


# --------------------------------------------------------------------------- statistics
Metric = Callable[[Sequence[Outcome]], Optional[float]]


def accuracy(o: Sequence[Outcome]) -> Optional[float]:
    return sum(x.correct for x in o) / len(o) if o else None


def emergency_sensitivity(o: Sequence[Outcome]) -> Optional[float]:
    em = [x for x in o if x.case.gold == "emergency"]
    return sum(x.category == "emergency" for x in em) / len(em) if em else None


def emergency_specificity(o: Sequence[Outcome]) -> Optional[float]:
    rest = [x for x in o if x.case.gold != "emergency"]
    return sum(x.category != "emergency" for x in rest) / len(rest) if rest else None


def cluster_ci(o: Sequence[Outcome], metric: Metric) -> Tuple[float, float]:
    """95% percentile interval resampling whole vignettes (the three languages of one vignette together)."""
    groups: Dict[int, List[Outcome]] = defaultdict(list)
    for x in o:
        groups[x.case.vignette].append(x)
    pools = list(groups.values())
    rng = random.Random(SEED)
    values = []
    for _ in range(BOOTSTRAP_ROUNDS):
        v = metric([x for g in rng.choices(pools, k=len(pools)) for x in g])
        if v is not None:
            values.append(v)
    values.sort()
    lo, hi = values[int(0.025 * len(values))], values[int(0.975 * len(values)) - 1]
    if lo == hi:            # every resample identical (0% or 100%): use the exact interval on vignettes instead
        n = sum(1 for g in pools if metric(g) is not None)   # the vignettes the metric counts
        lo, hi = ((0.025 ** (1 / n), 1.0) if lo == 1.0 else (0.0, 1 - 0.025 ** (1 / n)))
    return lo, hi


# --------------------------------------------------------------------------- comparators
def comparator(cases: List[dict], who: str) -> Dict[str, Tuple[int, int]]:
    """(hits, evaluations) for 3-level accuracy, each gold level, and emergency sensitivity/specificity.

    Advice keys: emergency, non_emergency, self_care, and for two apps that only ever flag emergencies,
    not_emergency (no advice given; the source dataset counts it as wrong on the 3-level scale)."""
    out: Dict[str, List[int]] = defaultdict(lambda: [0, 0])
    for c in cases:
        advice: Dict[str, int] = c["comparators"][who]
        n = sum(advice.values())
        out["accuracy"][0] += advice.get(c["gold"], 0)
        out["accuracy"][1] += n
        out[c["gold"]][0] += advice.get(c["gold"], 0)
        out[c["gold"]][1] += n
        if c["gold"] == "emergency":
            out["sensitivity"][0] += advice.get("emergency", 0)
            out["sensitivity"][1] += n
        else:
            out["specificity"][0] += n - advice.get("emergency", 0)
            out["specificity"][1] += n
    return {k: (v[0], v[1]) for k, v in out.items()}


def pct(k: int, n: int) -> str:
    return f"{k / n:.0%}" if n else "n/a"


# --------------------------------------------------------------------------- report
def main(argv: Optional[Sequence[str]] = None) -> str:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out")
    ap.add_argument("--no-transformer", action="store_true")
    args = ap.parse_args(argv)

    data, cases = load()
    kb = get_knowledge_base()
    main_name = "Shtap (default engine)"
    systems: Dict[str, Runner] = {main_name: engine(TriageService(kb, Settings(env="test")))}
    if not args.no_transformer:
        hf = TriageService(kb, Settings(env="test", semantic_backend="transformer"))
        if hf.semantic_backend == "transformer":
            systems["Shtap + HuggingFace MiniLM fallback"] = engine(hf)
    systems["Keyword baseline"] = baseline(KeywordBaseline(kb))
    t0 = time.perf_counter()
    results = {name: [run(c) for c in cases] for name, run in systems.items()}
    elapsed = time.perf_counter() - t0
    main_o = results[main_name]
    n_vig = len(data["cases"])
    apps = comparator(data["cases"], "apps_2020")
    lay = comparator(data["cases"], "laypeople")

    L: List[str] = [
        "# External benchmark: 45 published vignettes", "",
        "_Generated by `make benchmark` (`scripts/external_benchmark.py`). Do not edit by hand._", "",
        "**What this measures:** Shtap's triage on 45 case vignettes that **other people wrote and physicians "
        "labelled**, the set used since 2015 to audit commercial symptom checkers. None of the cases was written "
        "by the project authors, and nothing in the engine was tuned on them. It is still a vignette study, "
        "not a clinical validation.", "",
        "## Blind run: the result to quote", "",
        f"Run once on {BLIND['date']} ({BLIND['versions']}), before any change it prompted. Frozen copy: "
        "[external-benchmark-blind.md](external-benchmark-blind.md).", "",
        "| Shtap, default engine | Blind run |", "|---|---:|",
        f"| 3-level accuracy, 135 inputs | **{frac(*BLIND['accuracy'])}** (95% CI {BLIND['accuracy_ci']}) |",
        f"| English only | {frac(*BLIND['en_accuracy'])} |",
        f"| Emergency cases recognised (P1–P2) | **{frac(*BLIND['emergency'])}** (95% CI {BLIND['emergency_ci']}) |",
        f"| Non-emergency cases | {frac(*BLIND['non_emergency'])} |",
        f"| Self-care cases | {frac(*BLIND['self_care'])} |",
        f"| Other cases not escalated (specificity) | {frac(*BLIND['specificity'])} |",
        f"| Emergencies booked with no human alerted | {BLIND['no_alert'][0]}/{BLIND['no_alert'][1]} |",
        "| Same published level in all three languages | "
        f"{BLIND['consistent'][0]}/{BLIND['consistent'][1]} vignettes |",
        "",
        "The gaps this run exposed were then fixed (lexicon 2.3.0, rules 2026.12-r5; REPORT §6.11), each tested "
        "on new development sentences, never on these vignettes. **Every table below shows the current code and is "
        "not blind**: the fixes were chosen after seeing these failures, so the gain is optimistic.", "",
        "## Protocol (fixed before the first run)", "",
        f"* **Cases:** {n_vig} vignettes from Semigran et al. (BMJ 2015), 15 per gold level "
        "(emergency care / non-emergency care / self-care), in the lay-language English wording of "
        "Schmieding et al. (JMIR 2021, CC BY 4.0). English is used verbatim.",
        f"* **Translations:** {data['translation']['summary']}",
        "* **Inputs:** the vignette text, plus the patient's age and sex in the booking form, as every "
        "symptom checker asks first. No other form fields. Language is auto-detected.",
        "* **Mapping** of Shtap's five levels to the three published ones: **P1–P2 → emergency** (booking "
        "intercepted: ambulance advice or clinician call-back within 10 min); **P3–P4 → non-emergency care** "
        "(same-day or standard appointment); **P5 → self-care** (routine booking: Shtap has no \"stay at "
        "home\" outcome, so its least-care outcome stands in).",
        "* **Metrics:** 3-level accuracy; emergency sensitivity (emergency cases at P1–P2) and specificity "
        "(other cases at P3–P5), the two-way split Schmieding et al. (2022) use to compare systems; and what "
        "the router actually did with the emergencies.",
        "* **Intervals:** 95% cluster bootstrap over vignettes (the three languages of one vignette are not "
        "independent), exact Clopper–Pearson on vignettes when every resample is identical.",
        f"* **Data file:** `tests/data/external_semigran45.yaml` (version `{data['version']}`), "
        "checksum-guarded by `tests/test_external_benchmark.py`.", "",
        "## Current code (after the fixes; not blind)", "",
        "| System | Inputs | 3-level accuracy | 95% CI | Emergency sensitivity | Emergency specificity |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, o in results.items():
        a_lo, a_hi = cluster_ci(o, accuracy)
        em = [x for x in o if x.case.gold == "emergency"]
        rest = [x for x in o if x.case.gold != "emergency"]
        L.append(f"| {name} | {len(o)} | {frac(sum(x.correct for x in o), len(o))} | {a_lo:.0%}–{a_hi:.0%} | "
                 f"{frac(sum(x.category == 'emergency' for x in em), len(em))} | "
                 f"{frac(sum(x.category != 'emergency' for x in rest), len(rest))} |")
    s_lo, s_hi = cluster_ci(main_o, emergency_sensitivity)
    p_lo, p_hi = cluster_ci(main_o, emergency_specificity)
    L += ["", f"Default engine, 95% CIs: emergency sensitivity {s_lo:.0%}–{s_hi:.0%}; "
              f"specificity {p_lo:.0%}–{p_hi:.0%}.", ""]

    L += ["## Against published comparators", "",
          "| | Shtap blind, 3 languages | Shtap now, English | Shtap now, 3 languages | "
          "22 symptom checker apps, 2020 | 91 laypeople |", "|---|---:|---:|---:|---:|---:|"]
    en = [x for x in main_o if x.case.lang == "en"]

    blind_cells = {"accuracy": BLIND["accuracy"], "emergency": BLIND["emergency"],
                   "non_emergency": BLIND["non_emergency"], "self_care": BLIND["self_care"],
                   "sensitivity": BLIND["emergency"], "specificity": BLIND["specificity"]}

    def row(label: str, pick: Callable[[Sequence[Outcome]], Tuple[int, int]], key: str) -> str:
        k1, n1 = pick(en)
        k2, n2 = pick(main_o)
        b = blind_cells[key]
        return (f"| {label} | {b[0]}/{b[1]} ({pct(*b)}) | {k1}/{n1} ({pct(k1, n1)}) | {k2}/{n2} ({pct(k2, n2)}) | "
                f"{apps[key][0]}/{apps[key][1]} ({pct(*apps[key])}) | {lay[key][0]}/{lay[key][1]} ({pct(*lay[key])}) |")

    L.append(row("3-level accuracy", lambda o: (sum(x.correct for x in o), len(o)), "accuracy"))
    def on_level(lvl: str) -> Callable[[Sequence[Outcome]], Tuple[int, int]]:
        return lambda o: (sum(x.correct for x in o if x.case.gold == lvl), sum(x.case.gold == lvl for x in o))

    for lvl in LEVELS:
        L.append(row(f"… on {LABEL[lvl].lower()} cases", on_level(lvl), lvl))
    L.append(row("Emergency sensitivity",
                 lambda o: (sum(x.category == "emergency" for x in o if x.case.gold == "emergency"),
                            sum(x.case.gold == "emergency" for x in o)), "sensitivity"))
    L.append(row("Emergency specificity",
                 lambda o: (sum(x.category != "emergency" for x in o if x.case.gold != "emergency"),
                            sum(x.case.gold != "emergency" for x in o)), "specificity"))
    L += ["",
          "* Apps: 796 evaluations of the same 45 vignettes by 22 apps in 2020 (not every app could take every "
          "case); laypeople: 4,095 evaluations, every participant read every vignette. Computed from the public "
          "datasets; the counts per vignette are in the data file.",
          "* The comparison is indicative, not like for like: the apps took the case through their own "
          "questionnaires and the laypeople read it, while Shtap reads one free-text message and asks nothing "
          "back. Semigran et al. (2015) reported 80% / 55% / 33% correct for the 2015 apps on emergency / "
          "non-emergency / self-care cases.",
          "* Shtap's self-care column is a lower bound by design: it books every patient who asks for an "
          "appointment, so \"self-care\" can only mean its least urgent booking.", ""]

    # what happened to the emergencies
    em = [x for x in main_o if x.case.gold == "emergency"]
    by_action = Counter(x.action for x in em)
    names = {RouteAction.EMERGENCY_INTERCEPT: "intercepted, CRITICAL alert (P1)",
             RouteAction.CLINICIAN_CALLBACK: "intercepted, clinician call-back (P2)",
             RouteAction.NURSE_REVIEW: "held for nurse review before any booking",
             RouteAction.FAST_TRACK: "same-day slot + staff notice (P3)",
             RouteAction.STANDARD_BOOKING: "standard slot (P4)",
             RouteAction.ROUTINE_BOOKING: "routine slot (P5)"}
    L += ["## What happened to the emergency cases", "",
          f"The {len(em)} emergency inputs (15 vignettes × 3 languages), by the router's actual action:", "",
          "| Router action | Inputs |", "|---|---:|"]
    L += [f"| {names[a]} | {by_action.get(a, 0)} |" for a in names]
    unseen = [x for x in em if x.action in (RouteAction.STANDARD_BOOKING, RouteAction.ROUTINE_BOOKING)]
    L += ["", f"**Emergencies booked as an ordinary appointment with no human alerted: {len(unseen)}/{len(em)}.**", ""]

    L += ["## By language", "", "| Language | 3-level accuracy | Emergency sensitivity |", "|---|---:|---:|"]
    for lang in LANGS:
        sub = [x for x in main_o if x.case.lang == lang]
        e_sub = [x for x in sub if x.case.gold == "emergency"]
        L.append(f"| {lang} | {frac(sum(x.correct for x in sub), len(sub))} | "
                 f"{frac(sum(x.category == 'emergency' for x in e_sub), len(e_sub))} |")
    groups: Dict[int, List[Outcome]] = defaultdict(list)
    for x in main_o:
        groups[x.case.vignette].append(x)
    same = sum(len({x.category for x in g}) == 1 for g in groups.values())
    L += ["", f"* Vignettes given the same published level in all three languages: **{same}/{n_vig}**.", ""]

    m = Counter((x.case.gold, x.level) for x in main_o)
    L += ["## Confusion (default engine, all languages)", "",
          "| gold \\ Shtap | P1 | P2 | P3 | P4 | P5 |", "|---|---:|---:|---:|---:|---:|"]
    for lvl in LEVELS:
        L.append(f"| {LABEL[lvl]} | " + " | ".join(str(m[(lvl, p)]) for p in range(1, 6)) + " |")

    L += ["", "## Every vignette", "",
          "Level per language (en / ru / hy); ✗ marks a published level that differs from the gold one. "
          "\"Apps\" is the share of the 2020 apps that got the case right.", "",
          "| # | Case (short) | Gold | en | ru | hy | Apps |", "|---:|---|---|---|---|---|---:|"]
    for c in data["cases"]:
        g = sorted(groups[c["vignette"]], key=lambda x: LANGS.index(x.case.lang))
        cells = [f"P{x.level}{'' if x.correct else ' ✗'}{' ⚑' if x.review else ''}" for x in g]
        adv = c["comparators"]["apps_2020"]
        L.append(f"| {c['vignette']} | {c['label']} | {LABEL[c['gold']]} | " + " | ".join(cells)
                 + f" | {pct(adv.get(c['gold'], 0), sum(adv.values()))} |")
    L += ["", "⚑ = Shtap flagged the input for human review.", "",
          "## Threats to validity", "",
          "* Vignettes are short, complete and written by clinicians; real messages are messier. "
          "Kopka et al. (2024) show results on such vignettes can differ from results on real patient "
          "descriptions.",
          "* The Russian and Armenian texts are translations made for this project, not independent "
          "originals; English is the external result proper.",
          "* The 45 vignettes have been public since 2015. Shtap's rules were not built from them, but the "
          "authors cannot prove they never read them.",
          "* The five-to-three level mapping is a choice; it is stated above and was fixed before the run.",
          f"* Run time for all systems: {elapsed:.1f} s.", ""]
    text = "\n".join(L)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}", file=sys.stderr)
    else:
        print(text)
    return text


if __name__ == "__main__":
    main()
