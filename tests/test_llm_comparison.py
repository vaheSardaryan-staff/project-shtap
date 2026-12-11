"""The ChatGPT comparison's saved prompts and answers (docs/llm-comparison, scripts/llm_comparison.py)."""
from __future__ import annotations

import json
import re

import pytest

from scripts import llm_comparison as lc

PROMPTS, KEY = lc.build_prompts()


@pytest.mark.parametrize("name", sorted(PROMPTS))
def test_saved_prompt_is_what_the_script_builds(name):
    """The prompts sent to ChatGPT are reproducible from the corpora and fixed seeds."""
    assert (lc.DIR / "prompts" / f"{name}.txt").read_text(encoding="utf-8") == PROMPTS[name]


def test_saved_key_matches():
    assert json.loads((lc.DIR / "key.json").read_text()) == KEY


@pytest.mark.parametrize("name", sorted(PROMPTS))
def test_prompts_are_blind(name):
    """No case names, reference levels or gold labels reach the model."""
    text = PROMPTS[name]
    assert not re.search(r"\b(?:ho_\w+|sg\d\d)\b", text)
    # Gold labels never appear ("emergency" alone does: one published case mentions an "emergency inhaler").
    assert not re.search(r"\b(?:non_emergency|self_care|gold|level: \d)\b", text)
    assert len(KEY[name]) == lc.SIZE[name.split("-")[0]]


def test_every_batch_has_both_runs():
    answers = lc.read_answers(KEY)
    for run in lc.RUNS:
        assert len(answers[f"ChatGPT run {run}"]) == sum(lc.SIZE.values()) * len(lc.LANGS)
