"""Command-line demo: triage free text from the terminal.

    python -m scripts.demo "Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս" --age 58
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.triage import PatientInfo, TriageInput
from app.engine.triage_service import TriageService
from app.knowledge import get_knowledge_base

COLORS = {1: "\033[41;97m", 2: "\033[48;5;208;97m", 3: "\033[43;30m", 4: "\033[42;97m", 5: "\033[44;97m"}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("text")
    p.add_argument("--age", type=float)
    p.add_argument("--pregnant", action="store_true")
    p.add_argument("--comorbidity", action="append", default=[])
    a = p.parse_args()

    patient = PatientInfo(age_years=a.age, pregnant=True if a.pregnant else None,
                          comorbidities=tuple(a.comorbidity))
    r = TriageService(get_knowledge_base()).assess(TriageInput(text=a.text, patient=patient))

    pr = r.priority
    print(f"\n{COLORS[pr.level]} P{pr.level} {pr.code} \033[0m  score {pr.score}  "
          f"(lang {r.language.detected}{', mixed' if r.language.mixed else ''}, {r.processing_ms} ms)\n")
    for f in r.findings:
        mods = f" [{', '.join(f.modifiers)}]" if f.modifiers else ""
        print(f"  + {f.sctid:<10} {f.fsn:<45} ← “{f.evidence}”{mods} ({f.source})")
    for f in r.negated_findings:
        print(f"  - {f.sctid:<10} {f.fsn:<45} negated by “{f.negation_cue}”")
    for f in r.historical_findings:
        print(f"  ~ {f.sctid:<10} {f.fsn:<45} past history (“{f.temporal_cue}”)")
    if r.fired_rules:
        print("\n  Rules:")
        applied = {c.reference: c.points for c in r.score_breakdown if c.component == "rule"}
        for rule in r.fired_rules:
            pts = applied.get(rule.id, 0)
            eff = (f"+{pts:g} " if pts else "") + (f"floor P{rule.floor}" if rule.floor else "")
            print(f"    {rule.id:<30} {eff:<16} {rule.title}")
    print(f"\n  → {r.recommendation}")
    if r.requires_human_review:
        print(f"  ⚠ human review: {', '.join(r.review_reasons)}")
    print()


if __name__ == "__main__":
    main()
