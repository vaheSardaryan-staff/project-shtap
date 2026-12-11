"""Lay phrasings suggested by an LLM and reviewed before use (tests/data/suggested_phrases.yaml).

A development set: the lexicon was extended to cover it, so it checks fit and guards against regressions.
"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

DATA = Path(__file__).parent / "data"
SUGGESTED = yaml.safe_load((DATA / "suggested_phrases.yaml").read_text(encoding="utf-8"))["concepts"]


def cases(kind: str):
    return [pytest.param(key, item, id=f"{key}-{kind}-{item['lang']}-{i}")
            for key, spec in SUGGESTED.items() for i, item in enumerate(spec.get(kind) or [])]


@pytest.mark.parametrize("key,item", cases("present"))
def test_recognised(assess, key, item):
    """Recognised by the lexicon itself, not only by the fuzzy fallback."""
    result = assess(item["text"])
    finding = next((f for f in result.findings if f.key == key), None)
    assert finding is not None, (item["text"], [f.key for f in result.findings])
    assert finding.source != "semantic", finding


@pytest.mark.parametrize("key,item", cases("severe"))
def test_severe_forms_are_urgent(assess, key, item):
    result = assess(item["text"])
    assert key in {f.key for f in result.findings}, item["text"]
    assert result.priority.level <= 2, (item["text"], result.priority.level)


@pytest.mark.parametrize("key,item", cases("absent"))
def test_look_alikes_do_not_match(assess, key, item):
    result = assess(item["text"])
    assert key not in {f.key for f in result.findings}, (item["text"], [f.key for f in result.findings])


@pytest.mark.parametrize("key,item", cases("known_gap"))
@pytest.mark.xfail(strict=True, reason="known gap, recorded in suggested_phrases.yaml")
def test_known_gaps(assess, key, item):
    """Strict: when a gap is fixed this fails, so the line can move to `present`."""
    assert key in {f.key for f in assess(item["text"]).findings}


def test_dropped_lines_are_recorded_not_tested():
    for spec in SUGGESTED.values():
        for item in spec.get("dropped") or []:
            assert item.get("reason"), item


@pytest.mark.parametrize("text,key", [
    ("my nose is blocked but i can breathe fine through my mouth", "dyspnea"),
    ("i can lift my arm now", "hemiparesis"),
    ("I can sleep fine", "insomnia"),
    ("I can open my mouth", "trismus"),
])
def test_fuzzy_layer_respects_cant(kb, assess, text, key):
    """Lexicon 2.4 `fuzzy_polarity`: "can" must not fuzzy-match an exemplar that says "can't"."""
    assert key in kb.lexicon.exemplars          # a typo in the key would make this test vacuous
    assert key not in {f.key for f in assess(text).findings}


def test_cant_is_not_a_negation_cue(assess):
    """`fuzzy_polarity` words only steer the fuzzy layer; "can't sleep" is still a symptom."""
    assert "insomnia" in {f.key for f in assess("I can't sleep at night").findings}
