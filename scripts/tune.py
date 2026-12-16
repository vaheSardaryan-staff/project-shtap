"""Tune the semantic fallback's similarity threshold for each backend, on development data only.

    python -m scripts.tune                       # both backends (transformer if installed), table to stdout
    python -m scripts.tune --out docs/tuning.md  # write the report
    python -m scripts.tune --backend charngram

Data (never the held-out corpus):
  * level corpus: cross_lingual_cases.yaml + dev_probe_cases.yaml + adversarial_cases.yaml (3 languages each);
  * no-findings messages from cross_lingual_cases.yaml;
  * semantic_probes.yaml: misspellings and paraphrases the regex lexicon misses (positives) and
    look-alikes that must not match (negatives).

Objective, in order:
  1. most development inputs at the reference level (a fuzzy match must never cost a triage decision);
  2. most net correct fuzzy matches: positives recovered minus false findings (extra concepts on positives,
     forbidden concepts on negatives, any finding on a no-findings message);
  3. robustness: among thresholds tied on 1 and 2, the midpoint of the longest unbroken run.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import Settings  # noqa: E402
from app.domain.triage import PatientInfo, TriageInput  # noqa: E402
from app.engine.triage_service import TriageService  # noqa: E402
from app.knowledge import get_knowledge_base  # noqa: E402
from app.nlp.semantic import DEFAULT_THRESHOLDS  # noqa: E402

DATA = ROOT / "tests" / "data"
GRIDS = {
    "charngram": [round(0.40 + 0.02 * i, 2) for i in range(26)],     # 0.40 … 0.90
    "transformer": [round(0.80 + 0.01 * i, 2) for i in range(20)],   # 0.80 … 0.99
}


def _load(name: str) -> dict:
    return yaml.safe_load((DATA / name).read_text(encoding="utf-8"))


def _patient(fields: dict) -> PatientInfo:
    return PatientInfo(**{k: tuple(v) if isinstance(v, list) else v for k, v in fields.items()})


@dataclass(frozen=True)
class DevData:
    level_inputs: List[Tuple[str, PatientInfo, int, bool]]   # text, patient, reference, "or more urgent"
    no_findings: List[str]
    positives: List[dict]
    negatives: List[dict]


def load_dev() -> DevData:
    cross, dev, adv = _load("cross_lingual_cases.yaml"), _load("dev_probe_cases.yaml"), _load("adversarial_cases.yaml")
    inputs = []
    for sc in cross["scenarios"] + dev["scenarios"] + adv["scenarios"]:
        ref = sc.get("level", sc.get("level_at_most"))
        for text in sc["texts"].values():
            inputs.append((text, _patient(sc.get("patient", {})), ref, "level_at_most" in sc))
    probes = _load("semantic_probes.yaml")
    return DevData(inputs, list(cross["no_findings"]), probes["positives"], probes["negatives"])


@dataclass(frozen=True)
class Point:
    threshold: float
    agree: int
    under: int
    recovered: int
    false_findings: int

    @property
    def net(self) -> int:
        return self.recovered - self.false_findings


def score(svc: TriageService, threshold: float, data: DevData) -> Point:
    svc.extractor.semantic.threshold = threshold        # the Latin-script reader shares this matcher
    agree = under = 0
    for text, patient, ref, at_most in data.level_inputs:
        level = svc.assess(TriageInput(text=text, patient=patient)).priority.level
        agree += level == ref or (at_most and level < ref)
        under += level > ref
    recovered = false = 0
    for p in data.positives:
        keys = {f.key for f in svc.assess(TriageInput(text=p["text"])).findings}
        recovered += p["concept"] in keys
        false += len(keys - {p["concept"]})
    for n in data.negatives:
        keys = {f.key for f in svc.assess(TriageInput(text=n["text"])).findings}
        false += len(keys) if n["absent"] == "any" else len(keys & set(n["absent"]))
    for text in data.no_findings:
        false += len(svc.assess(TriageInput(text=text)).findings)
    return Point(threshold, agree, under, recovered, false)


def choose(points: Sequence[Point]) -> Tuple[Point, Tuple[float, float]]:
    """Best (agree, net); among ties, the midpoint of the longest unbroken run. Returns (choice, run)."""
    best = max((p.agree, p.net) for p in points)
    runs: List[List[Point]] = []
    for p in points:
        if (p.agree, p.net) == best:
            if runs and runs[-1][-1] is points[points.index(p) - 1]:
                runs[-1].append(p)
            else:
                runs.append([p])
    run = max(runs, key=len)
    return run[(len(run) - 1) // 2], (run[0].threshold, run[-1].threshold)


def tune(backend: str, data: DevData) -> Optional[Tuple[List[Point], Point, Tuple[float, float]]]:
    svc = TriageService(get_knowledge_base(), Settings(env="test", semantic_backend=backend))
    if svc.semantic_backend != backend:
        print(f"{backend}: not available, skipped (make install-ml)", file=sys.stderr)
        return None
    points = []
    for t in GRIDS[backend]:
        points.append(score(svc, t, data))
        print(f"  {backend} {t:.2f}  {points[-1]}", file=sys.stderr)
    choice, run = choose(points)
    return points, choice, run


def report(results: Dict[str, Tuple[List[Point], Point, Tuple[float, float]]], data: DevData) -> str:
    n_in, n_pos = len(data.level_inputs), len(data.positives)
    n_neg = len(data.negatives) + len(data.no_findings)
    out = [
        "# Threshold tuning",
        "",
        "_Generated by `python -m scripts.tune --out docs/tuning.md`. Do not edit by hand._",
        "",
        "The semantic fallback accepts a fuzzy match only when its similarity reaches a threshold. "
        "This report chooses that threshold for each backend **on development data only**; "
        "the frozen held-out corpus is never read.",
        "",
        f"* Level corpus: {n_in} development inputs (cross-lingual, development probes and adversarial sets).",
        f"* Fuzzy-layer probes (`tests/data/semantic_probes.yaml`): {n_pos} misspellings and paraphrases the "
        f"regex lexicon misses, and {n_neg} look-alikes and non-medical messages that must stay unmatched.",
        "* Objective, in order: (1) most inputs at the reference level; (2) most net correct fuzzy matches "
        "(recovered − false findings); (3) among ties, the midpoint of the longest unbroken run, so that the choice "
        "is not on a knife edge.",
        f"* Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC.",
        "",
        "## Result",
        "",
        "| Backend | Chosen threshold | Tied run | Configured default | Inputs at reference level "
        "| Probes recovered | False findings |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for backend, (_points, choice, run) in results.items():
        out.append(f"| {backend} | **{choice.threshold:.2f}** | {run[0]:.2f}–{run[1]:.2f} "
                   f"| {DEFAULT_THRESHOLDS[backend]:.2f} | {choice.agree}/{n_in} | {choice.recovered}/{n_pos} "
                   f"| {choice.false_findings} |")
    out += [
        "",
        "`tests/test_tuning.py` fails if a configured default (`app/nlp/semantic.py: DEFAULT_THRESHOLDS`) "
        "leaves its tied run, so the defaults stay the output of this procedure.",
    ]
    for backend, (points, choice, _run) in results.items():
        out += ["", f"## Sweep: {backend}", "",
                "| Threshold | At reference level | Under-triaged | Probes recovered | False findings | Net |",
                "|---:|---:|---:|---:|---:|---:|"]
        for p in points:
            mark = " ←" if p is choice else ""
            out.append(f"| {p.threshold:.2f}{mark} | {p.agree}/{n_in} | {p.under} | {p.recovered}/{n_pos} "
                       f"| {p.false_findings} | {p.net} |")
    out += ["", "## Reading the result", "",
            "* The level corpus barely moves across the sweep: on well-formed sentences the regex lexicon does "
            "the work. The threshold is therefore decided by the probes, which exist to exercise the fallback.",
            "* The character-trigram backend recovers misspellings; the HuggingFace MiniLM backend (int8 ONNX) "
            "recovers some paraphrases but few typos, and at low thresholds it pairs unrelated phrases across "
            "languages, which is why its threshold sits much higher.",
            "* Since lexicon 2.6 the typo layer (`app/nlp/spelling.py`) runs before the fallback and corrects some "
            "misspelled probes itself (one swapped, missing or extra letter), so they count as recovered at every "
            "threshold; the fallback still handles the rest.",
            "* These probes are development data written by the authors, so the counts measure fit, not "
            "generalisation.", ""]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--backend", choices=sorted(GRIDS), action="append")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    data = load_dev()
    results = {}
    for backend in args.backend or ["charngram", "transformer"]:
        r = tune(backend, data)
        if r:
            results[backend] = r
    text = report(results, data)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}", file=sys.stderr)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
