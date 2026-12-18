"""Clinical probe (fourth review, REPORT §6.15): emergencies in a clinician's wording stay caught.

tests/data/clinical_probe_cases.yaml holds 74 messages written the way a clinician on a jury would test the
tool, plus false-positive guards ("fever not responding to paracetamol" is not an unresponsive patient) and
cases that must still be read ("it hasn't stopped bleeding"). It is development data: the lexicon was
fixed against it, so it guards against regressions and is not evidence of generalisation.
"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

DATA = Path(__file__).parent / "data" / "clinical_probe_cases.yaml"
CASES = yaml.safe_load(DATA.read_text(encoding="utf-8"))["cases"]


def _fields(case: dict) -> dict:
    return {k: case[k] for k in ("age", "sex", "pregnant") if k in case}


def test_probe_file_shape():
    assert len(CASES) >= 100
    langs = {c["lang"] for c in CASES}
    assert {"en", "ru", "hy", "latin"} <= langs
    assert len({c["text"] for c in CASES}) == len(CASES), "duplicate probe text"
    for c in CASES:
        assert set(c["ok"]) <= {1, 2, 3, 4, 5} and c["ok"], c["text"]


@pytest.mark.parametrize("case", CASES, ids=[c["text"][:50] for c in CASES])
def test_probe_case(assess, case):
    fields = _fields(case)
    if "age" in fields:
        fields["age_years"] = fields.pop("age")
    result = assess(case["text"], **fields)
    found = {f.key for f in result.findings}
    detail = f"{case['text']!r}: P{result.priority.level}, findings {sorted(found)}, " \
             f"rules {[r.id for r in result.fired_rules]}"
    assert result.priority.level in case["ok"], detail
    for key in case.get("absent", ()):
        assert key not in found, detail
    for key in case.get("present", ()):
        assert key in found, detail


def test_emergencies_are_never_booked_without_an_alert(assess):
    """Every probe whose acceptable levels are all P1-P2 must at least be intercepted."""
    emergencies = [c for c in CASES if max(c["ok"]) <= 2]
    assert len(emergencies) >= 40
    for c in emergencies:
        fields = _fields(c)
        if "age" in fields:
            fields["age_years"] = fields.pop("age")
        assert assess(c["text"], **fields).priority.level <= 2, c["text"]
