"""Armenian and Russian typed in Latin letters (app/nlp/romanized.py)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from app.domain.triage import TriageInput
from app.nlp.romanized import MIN_LETTERS, LatinReader, canonical, loosen_pattern, transliterate

DATA = Path(__file__).parent / "data"
ROMANIZED = yaml.safe_load((DATA / "romanized_cases.yaml").read_text(encoding="utf-8"))["cases"]
# Development corpora only: the held-out corpus is never a test (see scripts/evaluate.py).
DEV_SCENARIOS = {
    sc["id"]: sc
    for name in ("cross_lingual_cases.yaml", "dev_probe_cases.yaml")
    for sc in yaml.safe_load((DATA / name).read_text(encoding="utf-8"))["scenarios"]
}


@pytest.fixture(scope="module")
def reader(kb):
    return LatinReader(kb)


# ------------------------------------------------------------------ the corpus
@pytest.mark.parametrize("case,lang", [
    pytest.param(c, lang, id=f"{c['mirrors']}-{lang}-latn") for c in ROMANIZED for lang in ("hy", "ru")
])
def test_romanized_matches_native_script(assess, case, lang):
    """Romanized text is read in its own language and gives the native-script result."""
    scenario = DEV_SCENARIOS[case["mirrors"]]
    fields = scenario.get("patient", {})
    native = assess(scenario["texts"][lang], **fields)
    latin = assess(case[lang], **fields)

    assert latin.language.detected == lang and latin.language.romanized, latin.language
    assert latin.language.response_language == lang      # the answer comes back in the patient's language
    assert latin.priority.level == native.priority.level, (
        f"{case[lang]!r} → {latin.normalized_text!r}: P{latin.priority.level}, native P{native.priority.level}")
    assert {f.key for f in latin.findings} == {f.key for f in native.findings}
    assert {f.key for f in latin.negated_findings} == {f.key for f in native.negated_findings}


def test_corpus_mirrors_known_scenarios():
    assert ROMANIZED and all(c["mirrors"] in DEV_SCENARIOS for c in ROMANIZED)
    for c in ROMANIZED:
        assert not re.search(r"[^\x00-\x7f]", c["hy"] + c["ru"]), f"non-Latin letter in {c['mirrors']}"


@pytest.mark.parametrize("scenario_id", sorted(DEV_SCENARIOS))
def test_english_stays_english(assess, scenario_id):
    result = assess(DEV_SCENARIOS[scenario_id]["texts"]["en"])
    assert result.language.detected == "en" and not result.language.romanized


# ------------------------------------------------------------------ choosing a reading
class TestReading:
    @pytest.mark.parametrize("text,lang", [
        ("barev, uzum em grancvel", "hy"),               # nothing clinical: decided by spelling
        ("privet, khochu zapisatsya k vrachu", "ru"),
        ("I need an appointment please", "en"),
        ("Pokhozhe, u mamy insult", "ru"),               # "insult" is a stroke in both languages
        ("Karcum em mayriks insult e stanum", "hy"),
    ])
    def test_language(self, reader, text, lang):
        assert reader.read(text).lang == lang

    def test_findings_decide_first(self, reader):
        reading = reader.read("glukhs shat cavum e")
        assert reading.lang == "hy" and reading.decided_by == "findings"
        assert reading.evidence["hy"][0] > reading.evidence["en"][0]

    def test_ties_go_to_spelling(self, reader):
        # "insult" is a stroke in Armenian and in Russian; the spelling decides which language it is.
        for text, lang in (("Pokhozhe, u mamy insult", "ru"), ("Karcum em mayriks insult e stanum", "hy")):
            reading = reader.read(text)
            assert reading.lang == lang
            if reading.decided_by != "findings":
                assert reading.decided_by == "spelling"

    def test_english_word_that_is_an_armenian_symptom(self, reader):
        # "can" is ցան (a rash) in Armenian, but the sentence is far more typical of English.
        reading = reader.read("Can I reschedule my appointment to Friday afternoon?")
        assert reading.lang == "en" and reading.evidence["hy"][0] is None

    @pytest.mark.parametrize("text", ["asdkjhasd qweqwe zxczxc", "gefefefefefdsfsgfdfd", "lorem ipsum dolor sit amet"])
    def test_keyboard_mashing_stays_english(self, reader, text):
        # Nothing clinical anywhere and no word the lexicon knows: not "detected" as Armenian or Russian.
        assert reader.read(text).lang == "en"

    @pytest.mark.parametrize("text", ["ok", "barev", "hi", "privet"])
    def test_short_text_stays_english(self, reader, text):
        assert sum(ch.isalpha() for ch in text) < MIN_LETTERS
        assert reader.read(text).lang == "en"

    def test_language_field_only_sets_the_answer_language(self, service):
        # The API's `language` asks for the answer in that language; it does not say what the text is.
        result = service.assess(TriageInput(text="golova bolit", language="en"))
        assert result.language.detected == "ru" and result.language.romanized
        assert result.language.response_language == "en"

    def test_mixed_script_is_not_transliterated(self, assess):
        result = assess("у меня bolit голова")
        assert not result.language.romanized

    def test_negation_survives_romanization(self, assess):
        result = assess("jermutyun chunem, bayc hazum em")
        assert {f.key for f in result.findings} == {"cough"}
        assert {f.key for f in result.negated_findings} == {"fever"}

    def test_romanized_emergency_is_p1(self, assess):
        assert assess("babushka upala i ne dyshit").priority.level == 1
        assert assess("tatiks ynkav u chi shnchum").priority.level == 1

    def test_modifiers_are_widened_too(self, assess):
        # "silnaya" lacks the soft sign of сильная; "uzhex" types ղ as x. Both must still read as severe.
        ru = next(f for f in assess("silnaya bol v zhivote").findings if f.key == "abdominal_pain")
        hy = next(f for f in assess("uzhex vorovayni cav").findings if f.key == "abdominal_pain")
        assert "severe" in ru.modifiers and "severe" in hy.modifiers


# ------------------------------------------------------------------ building blocks
class TestTransliteration:
    @pytest.mark.parametrize("latin,native", [
        ("glukhs", "գլուխս"),
        ("cavum", "ցավում"),
        ("e", "է"),
        ("a", "է"),                   # colloquial "is": "cavum a" = ցավում է
        ("ynkav", "ընկավ"),           # initial y before a consonant is the schwa ը
        ("demqy", "դեմքը"),           # so is a final y after a consonant
        ("mayrik", "մայրիկ"),         # y after a vowel is յ
        ("vorovayn", "որովայն"),      # initial "vo" is ո
        ("yerexa", "երեխա"),          # initial "ye" is ե
        ("dzhvar", "դժվար"),
    ])
    def test_armenian(self, latin, native):
        assert transliterate(latin, "hy") == native

    @pytest.mark.parametrize("latin,native", [
        ("golova", "голова"),
        ("bolit", "болит"),
        ("moy", "мой"),
        ("zhivot", "живот"),
        ("kruzhitsya", "кружится"),   # -tsya is т + ся, not ц
        ("shchitovidka", "щитовидка"),
        ("plokho", "плохо"),
        ("ploxo", "плохо"),
        ("sil'no", "сильно"),
    ])
    def test_russian(self, latin, native):
        assert transliterate(latin, "ru") == native

    def test_keeps_digits_and_punctuation(self):
        assert transliterate("temperatura 39,8!", "ru") == "температура 39,8!"

    def test_snaps_known_words(self, reader):
        assert reader.native("che", "hy") == "չէ"
        assert reader.native("jermutyun", "hy") == "ջերմություն"


class TestLoosening:
    def test_letters_accept_confusions(self):
        rx = re.compile(loosen_pattern("ցավ", "hy"))
        assert rx.fullmatch("ծավ") and rx.fullmatch("ցավ")

    def test_escapes_are_untouched(self):
        assert loosen_pattern(r"ցավ\w*", "hy").endswith(r"\w*")

    def test_existing_sets_are_extended(self):
        assert loosen_pattern("[ցա]", "hy") == "[ցծա]"

    def test_dropped_letters_become_optional(self):
        rx = re.compile(loosen_pattern("боль", "ru"))
        assert rx.fullmatch("бол") and rx.fullmatch("боль")

    def test_optional_letter_before_quantifier_is_left_alone(self):
        re.compile(loosen_pattern("ь+", "ru"))   # must stay a valid pattern

    def test_other_alphabets_unchanged(self):
        assert loosen_pattern("pain|боль", "hy") == "pain|боль"

    def test_canonical(self):
        assert canonical("ծավ", "hy") == canonical("ցավ", "hy")
        assert canonical("боль", "ru") == canonical("бол", "ru")
        assert canonical("Pain", "en") == "pain"
