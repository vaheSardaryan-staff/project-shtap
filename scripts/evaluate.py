"""Evaluate the classifier on the cross-lingual corpus and print a Markdown report.

    python -m scripts.evaluate            # report to stdout
    python -m scripts.evaluate --out docs/evaluation.md
"""
from __future__ import annotations

import argparse
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.engine.triage_service import TriageService  # noqa: E402
from app.knowledge import get_knowledge_base  # noqa: E402
from app.schemas import TriageRequest  # noqa: E402

LANGS = ("hy", "ru", "en")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", default=str(ROOT / "tests" / "data" / "cross_lingual_cases.yaml"))
    parser.add_argument("--out")
    args = parser.parse_args()

    corpus = yaml.safe_load(Path(args.corpus).read_text(encoding="utf-8"))
    svc = TriageService(get_knowledge_base())

    level_ok = defaultdict(int)
    total = defaultdict(int)
    concept_hit = defaultdict(int)
    concept_total = defaultdict(int)
    under_triage = defaultdict(int)
    over_triage = defaultdict(int)
    confusion = defaultdict(int)
    invariant = 0
    latencies = []

    for sc in corpus["scenarios"]:
        expected = sc.get("level", sc.get("level_at_most"))
        levels = set()
        for lang in LANGS:
            t0 = time.perf_counter()
            r = svc.assess(TriageRequest(text=sc["texts"][lang], patient=sc.get("patient", {})))
            latencies.append((time.perf_counter() - t0) * 1000)
            got = r.priority.level
            levels.add(got)
            total[lang] += 1
            ok = got == expected or ("level_at_most" in sc and got <= expected)
            level_ok[lang] += ok
            if not ok:
                (under_triage if got > expected else over_triage)[lang] += 1
            confusion[(expected, got)] += 1
            present = {f.key for f in r.findings}
            for c in sc.get("concepts", []):
                concept_total[lang] += 1
                concept_hit[lang] += c in present
        invariant += len(levels) == 1

    fp = sum(bool(svc.assess(TriageRequest(text=t)).findings) for t in corpus["no_findings"])

    lines = ["# Evaluation report", "",
             f"Knowledge base: `{svc.kb.versions}` · semantic backend: `{svc.semantic_backend}`", "",
             "| Language | Cases | Level accuracy | Under-triage | Over-triage | Concept recall |",
             "|---|---:|---:|---:|---:|---:|"]
    for lang in LANGS:
        lines.append(
            f"| {lang} | {total[lang]} | {level_ok[lang] / total[lang]:.1%} | {under_triage[lang]} | "
            f"{over_triage[lang]} | {concept_hit[lang] / max(1, concept_total[lang]):.1%} |")
    n = len(corpus["scenarios"])
    lines += ["",
              f"* Cross-lingual invariance (same level in hy/ru/en): **{invariant}/{n}**",
              f"* False positives on administrative messages: **{fp}/{len(corpus['no_findings'])}**",
              "* Scenarios specified as *at least* a level (`level_at_most`) count as correct when "
              "classified more urgently; they appear off-diagonal in the matrix below.",
              f"* Latency per assessment: p50 **{statistics.median(latencies):.2f} ms**, "
              f"p95 **{sorted(latencies)[int(0.95 * len(latencies)) - 1]:.2f} ms**",
              "", "## Confusion matrix (rows = expected, columns = predicted)", "",
              "| expected \\ predicted | P1 | P2 | P3 | P4 | P5 |", "|---|---:|---:|---:|---:|---:|"]
    for e in range(1, 6):
        lines.append(f"| P{e} | " + " | ".join(str(confusion[(e, p)]) for p in range(1, 6)) + " |")
    report = "\n".join(lines) + "\n"
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
