"""The patient's own words behind each finding (Assessment.source_text + highlights)."""
from __future__ import annotations

import pytest
import yaml

from app.nlp.normalizer import normalize, normalize_with_offsets
from tests.conftest import DATA


def _all_texts():
    # Development corpora only: the held-out corpus is never a test (see scripts/evaluate.py).
    for name in ("cross_lingual_cases.yaml", "dev_probe_cases.yaml"):
        data = yaml.safe_load((DATA / name).read_text(encoding="utf-8"))
        for sc in data["scenarios"]:
            yield from sc["texts"].values()
        yield from data.get("no_findings", [])


class TestNormalizeWithOffsets:
    def test_same_text_as_normalize_on_every_corpus_sentence(self):
        for text in _all_texts():
            assert normalize_with_offsets(text)[1] == normalize(text), text

    @pytest.mark.parametrize("text", [
        "  Боли́т   ГОЛОВА\u00a0 ", "Ցավո՞ւմ է։ Գլուխս", "Ёлка — «тест»", "a\tb\n\nc", "Ա: բ", "", "   ",
    ])
    def test_edge_cases(self, text):
        source, normalized, offsets = normalize_with_offsets(text)
        assert normalized == normalize(text)
        assert len(offsets) == len(normalized)
        for ch, (a, b) in zip(normalized, offsets, strict=True):
            original = source[a:b]
            assert ch == " " and original.isspace() or ch in original.lower().replace("ё", "е") + ".,\"'-", (ch, original)


def words(result):
    return [(result.source_text[h.start:h.end], h.status, h.key) for h in result.highlights]


class TestHighlights:
    def test_present_negated_and_past(self, assess):
        result = assess("I had chest pain last year. No fever, but a bad cough now")
        assert words(result) == [("chest pain", "historical", "chest_pain"), ("fever", "negated", "fever"),
                                 ("cough", "present", "cough")]

    def test_original_case_spacing_and_marks_are_kept(self, assess):
        result = assess("  Голова   боли́т,  температура 38,5 ")
        assert result.source_text == "  Голова   боли́т,  температура 38,5 "
        assert ("Голова   боли́т", "present", "headache") in words(result)

    def test_armenian_proximity_match_covers_the_phrase(self, assess):
        result = assess("Կուրծքս ուժեղ ցավում է, տալիս է ձախ ձեռքիս")
        assert ("Կուրծքս ուժեղ ցավում", "present", "chest_pain") in words(result)

    def test_romanized_text_is_highlighted_in_latin_letters(self, assess):
        result = assess("jermutyun chunem, bayc hazum em")
        assert result.language.romanized
        assert words(result) == [("jermutyun", "negated", "fever"), ("hazum", "present", "cough")]

    def test_fuzzy_match_is_marked_approximate(self, assess):
        result = assess("shortnes of breth when walking")
        assert [(result.source_text[h.start:h.end], h.approximate) for h in result.highlights] == [
            ("shortnes of breth", True)]

    def test_nothing_recognised_means_no_highlights(self, assess):
        result = assess("gefefefefefdsfsgfdfd")
        assert result.highlights == [] and result.source_text == "gefefefefefdsfsgfdfd"

    def test_highlights_never_overlap(self, assess):
        for text in _all_texts():
            spans = [(h.start, h.end) for h in assess(text).highlights]
            assert all(a_end <= b_start for (_, a_end), (b_start, _) in zip(spans, spans[1:], strict=False)), text

    def test_terms_are_in_the_response_language(self, service):
        from app.domain.triage import TriageInput
        result = service.assess(TriageInput(text="кашель", language="en"))
        assert [h.term for h in result.highlights] == ["Cough"]


class TestNotUnderstood:
    @pytest.mark.parametrize("text,lang,phrase", [
        ("gefefefefefdsfsgfdfd", "en", "could not be assessed"),
        ("Hello, I need an appointment", "en", "could not be assessed"),
        ("barev, uzum em grancvel", "hy", "շտապությունը չի գնահատվել"),
        ("ывапывапывап", "ru", "срочность не оценена"),
    ])
    def test_no_verdict_and_no_self_care_advice(self, assess, text, lang, phrase):
        result = assess(text)
        assert result.review_reasons == ["no_recognised_symptoms"]
        assert result.language.response_language == lang
        assert phrase in result.recommendation and "103 / 112" in result.recommendation
        assert "Self-care" not in result.recommendation and "самопомощь" not in result.recommendation

    def test_check_does_not_promise_a_nurse(self, assess):
        # /triage alone sends nothing to staff; only a held booking may say a nurse will review it.
        result = assess("shortnes of breth when walking")
        assert result.requires_human_review
        assert "will review your request" not in result.recommendation
        assert "should be confirmed by a nurse" in result.recommendation
