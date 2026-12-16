"""Typo layer (lexicon 2.6, app/nlp/spelling.py): one-edit corrections towards lexicon stems."""
from __future__ import annotations

import pytest

from app.core.config import Settings
from app.domain.triage import TriageInput
from app.engine.triage_service import TriageService
from app.nlp.extractor import SymptomExtractor
from app.nlp.spelling import one_edit, stems_of
from app.nlp.tokenizer import TokenStream


@pytest.fixture(scope="module")
def corrector(kb):
    return SymptomExtractor(kb).spelling


@pytest.mark.parametrize("typed,stem,edit", [
    ("blede", "bleed", "swap"),
    ("bled", "bleed", "insert"),
    ("bleeed", "bleed", "delete"),
    ("blerd", "bleed", "substitute"),
    ("pain", "pains", None),          # missing LAST letter of the stem: the word merely starts like it
    ("blxxd", "bleed", None),
])
def test_one_edit(typed, stem, edit):
    assert one_edit(typed, stem) == edit


def test_stems_skip_lookarounds_and_classes():
    assert stems_of([r"(?<!\w)(?:кров(?!ать)\w*)(?!\w)"]) == {"кров"}
    assert stems_of([r"(\d{2})\s*[cfсф]?temp\w*"]) == {"temp"}


@pytest.mark.parametrize("typed,fixed", [
    ("bledeing", "bleeding"), ("convlusing", "convulsing"), ("headahce", "headache"), ("chets", "chest"),
    ("seziure", "seizure"), ("unconsious", "unconscious"), ("temprature", "temperature"),
    ("крвоью", "кровью"), ("серцебиение", "сердцебиение"), ("бесонница", "бессонница"),
    ("сильенйшая", "сильнейшая"),      # a swap across the end of the stem «сильн»
])
def test_typos_are_corrected(corrector, typed, fixed):
    assert corrector.candidate(typed) == fixed


@pytest.mark.parametrize("word", [
    "question",    # not the nausea stem "queas" + "tion"
    "fewer",       # one wrong letter is not corrected: "fever"
    "breeding",    # nor here: "bleeding"
    "painting",    # "pain" + "ting" is not a typo
    "кровать",     # a bed: the blood stem «кров» excludes it on purpose
    "dizy",        # too short to correct safely
])
def test_look_alikes_are_left_alone(corrector, word):
    assert corrector.candidate(word) is None


@pytest.fixture(scope="module")
def svc(kb):
    return TriageService(kb, Settings(env="test"))


@pytest.mark.parametrize("text,level", [
    ("My wife just gave birth and is bledeing very heavily", 1),
    ("He has been convlusing for 10 minutes and it won't stop", 1),
    ("Меня рвёт крвоью", 2),
    ("The worst heaadche I've ever had, it started suddenly", 2),   # inside the "worst … ever" phrase
    ("Темпреатура 39,8, озноб, ломота в теле", 3),                   # a temperature word, not a symptom
    ("My arm is broken and the bone came thorugh the skin", 2),        # a modifier word
])
def test_typo_keeps_the_urgency(svc, text, level):
    assert svc.assess(TriageInput(text)).priority.level == level


def test_evidence_and_highlight_point_at_what_was_typed(svc):
    text = "My wife just gave birth and is bledeing very heavily"
    result = svc.assess(TriageInput(text))
    bleeding = next(f for f in result.findings if f.key == "bleeding")
    assert bleeding.evidence == "bledeing" and text[slice(*bleeding.span)] == "bledeing"
    highlight = next(h for h in result.highlights if h.key == "bleeding")
    assert text[highlight.start:highlight.end] == "bledeing" and highlight.approximate


@pytest.mark.parametrize("text", [
    "I have a question about my bill", "fewer people at work today", "I play the piano every evening",
    "Хочу записаться на приём к терапевту", "Ուզում եմ գրանցվել թերապևտի մոտ",
])
def test_ordinary_messages_get_no_findings(svc, text):
    assert svc.assess(TriageInput(text)).findings == []


def test_clean_development_text_is_never_rewritten(kb):
    """The layer only acts on typos: none of the clean development sentences is changed."""
    from scripts.evaluate import DATA, load_cases
    extractor = SymptomExtractor(kb)
    cases = load_cases([DATA / "cross_lingual_cases.yaml", DATA / "dev_probe_cases.yaml"])
    texts = [c.text for c in cases]
    rewritten = [t for t in texts if extractor._typo_fixes(t.lower(), TokenStream(t.lower()))]
    assert rewritten == []


def test_switch_off_for_ablation(kb):
    off = TriageService(kb, Settings(env="test", spelling=False))
    assert off.assess(TriageInput("My wife just gave birth and is bledeing very heavily")).priority.level > 1
