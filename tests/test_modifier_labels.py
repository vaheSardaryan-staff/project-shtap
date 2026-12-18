"""Every lexicon modifier has a patient-facing label in all three languages.

Without one the result page shows the raw key ("worst_ever" was shown that way before lexicon 2.6).
"""
from __future__ import annotations

import re
from pathlib import Path

PATIENT_TS = Path(__file__).resolve().parents[1] / "frontend" / "src" / "i18n" / "patient.ts"


def _modifier_labels() -> dict:
    src = PATIENT_TS.read_text(encoding="utf-8")
    block = src.split("export const MODIFIER_TEXT", 1)[1].split("\n};", 1)[0]
    return {m.group(1): m.group(2) for m in re.finditer(r"^\s+(\w+): \{(.*)\},\s*$", block, re.M)}


def test_every_modifier_has_a_label(kb):
    labels = _modifier_labels()
    missing = sorted(set(kb.lexicon.modifiers) - set(labels))
    assert not missing, f"add these to MODIFIER_TEXT in {PATIENT_TS.name}: {missing}"
    for key, body in labels.items():
        for lang in ("en", "ru", "hy"):
            assert re.search(rf'\b{lang}: "[^"]+"', body), f"{key}: no {lang} label"
