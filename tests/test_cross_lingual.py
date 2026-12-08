"""Corpus-driven cross-lingual evaluation (tests/data/cross_lingual_cases.yaml)."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml

DATA = Path(__file__).parent / "data"
CORPUS = yaml.safe_load((DATA / "cross_lingual_cases.yaml").read_text(encoding="utf-8"))
DEV_PROBES = yaml.safe_load((DATA / "dev_probe_cases.yaml").read_text(encoding="utf-8"))
ADVERSARIAL = yaml.safe_load((DATA / "adversarial_cases.yaml").read_text(encoding="utf-8"))
# The held-out corpus is deliberately not a test (see scripts/evaluate.py).
SCENARIOS = CORPUS["scenarios"] + DEV_PROBES["scenarios"] + ADVERSARIAL["scenarios"]
CASES = [
    pytest.param(sc, lang, id=f"{sc['id']}-{lang}")
    for sc in SCENARIOS for lang in ("hy", "ru", "en")
]
HELDOUT_SHA256 = "77edb6046f61dacfa396e48ee02d51b223db4680755688ed89aa5fd7199b0e9c"


@pytest.mark.parametrize("scenario,lang", CASES)
def test_scenario(assess, scenario, lang):
    text = scenario["texts"][lang]
    result = assess(text, **scenario.get("patient", {}))
    present = {f.key for f in result.findings}
    negated = {f.key for f in result.negated_findings}

    if "level" in scenario:
        assert result.priority.level == scenario["level"], (
            f"{text!r}: got P{result.priority.level} score={result.priority.score} "
            f"rules={[r.id for r in result.fired_rules]} findings={sorted(present)}")
    if "level_at_most" in scenario:
        assert result.priority.level <= scenario["level_at_most"]
    assert set(scenario.get("concepts", [])) <= present, f"missing in {text!r}: {present}"
    assert not set(scenario.get("absent", [])) & present
    assert set(scenario.get("negated", [])) <= negated
    assert set(scenario.get("flags", [])) <= set(result.flags)
    if scenario.get("expect_pregnant"):
        assert result.demographics.pregnant
    assert result.language.detected == lang


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s["id"])
def test_cross_lingual_invariance(assess, scenario):
    """The same vignette must receive the same priority in every language."""
    levels = {
        lang: assess(text, **scenario.get("patient", {})).priority.level
        for lang, text in scenario["texts"].items()
    }
    assert len(set(levels.values())) == 1, levels


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s["id"])
def test_cross_lingual_concept_agreement(assess, scenario):
    """Expected SNOMED CT codes are identical across languages."""
    expected = set(scenario.get("concepts", []))
    codes = {
        lang: {f.sctid for f in assess(text, **scenario.get("patient", {})).findings if f.key in expected}
        for lang, text in scenario["texts"].items()
    }
    assert codes["hy"] == codes["ru"] == codes["en"]


@pytest.mark.parametrize("text", CORPUS["no_findings"])
def test_administrative_messages_have_no_findings(assess, text):
    result = assess(text)
    assert result.findings == []
    assert result.requires_human_review  # never silently auto-classified


def test_corpus_size():
    """Guard: the evaluation corpus covers all five levels in three languages."""
    levels = {sc.get("level", sc.get("level_at_most")) for sc in CORPUS["scenarios"]}
    assert levels == {1, 2, 3, 4, 5}
    assert len(CASES) >= 90


def test_heldout_corpus_is_frozen():
    """Editing the held-out set after seeing results would invalidate the evaluation."""
    digest = hashlib.sha256((DATA / "heldout_cases.yaml").read_bytes()).hexdigest()
    assert digest == HELDOUT_SHA256, "heldout_cases.yaml changed: add a new versioned file instead"


def test_scenario_ids_are_unique():
    ids = [sc["id"] for sc in SCENARIOS]
    assert len(ids) == len(set(ids)), sorted({i for i in ids if ids.count(i) > 1})


def test_dev_and_heldout_texts_do_not_overlap():
    heldout = yaml.safe_load((DATA / "heldout_cases.yaml").read_text(encoding="utf-8"))
    held = {t.lower() for sc in heldout["scenarios"] for t in sc["texts"].values()}
    dev = {t.lower() for sc in SCENARIOS for t in sc["texts"].values()}
    assert not held & dev
