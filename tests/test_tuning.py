"""The semantic thresholds are the output of scripts/tune.py on development data (docs/tuning.md)."""
from __future__ import annotations

import pytest

from app.core.config import Settings
from app.engine.triage_service import TriageService
from app.nlp.semantic import DEFAULT_THRESHOLDS
from scripts.tune import GRIDS, choose, load_dev, score


@pytest.fixture(scope="module")
def data():
    return load_dev()


def test_probes_exercise_the_fallback_not_the_lexicon(kb, data):
    """A positive probe the regex lexicon already matches would not test the fuzzy layer.

    The typo layer (lexicon 2.6) is switched off too: some probes are typos it now corrects."""
    lexicon_only = TriageService(kb, Settings(env="test", semantic_backend="none", spelling=False))
    from app.domain.triage import TriageInput
    caught = [p["text"] for p in data.positives
              if p["concept"] in {f.key for f in lexicon_only.assess(TriageInput(text=p["text"])).findings}]
    assert not caught


def test_no_heldout_sentence_is_used_for_tuning(data):
    import yaml

    from scripts.tune import DATA
    held = yaml.safe_load((DATA / "heldout_cases.yaml").read_text(encoding="utf-8"))
    held_texts = {t.lower() for sc in held["scenarios"] for t in sc["texts"].values()}
    used = {t.lower() for t, *_ in data.level_inputs} | {p["text"].lower() for p in data.positives + data.negatives}
    assert not held_texts & used


def test_charngram_default_is_the_tuned_threshold(kb, data):
    svc = TriageService(kb, Settings(env="test", semantic_backend="charngram"))
    points = [score(svc, t, data) for t in GRIDS["charngram"]]
    _choice, (low, high) = choose(points)
    assert low <= DEFAULT_THRESHOLDS["charngram"] <= high
    at_default = next(p for p in points if p.threshold == DEFAULT_THRESHOLDS["charngram"])
    assert at_default.agree == len(data.level_inputs) and at_default.false_findings == 0
