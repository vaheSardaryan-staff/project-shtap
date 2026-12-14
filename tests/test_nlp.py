"""NLP layer: normalisation, language ID, negation, modifiers, vitals, demographics."""
from __future__ import annotations

import pytest

from app.nlp.language import detect_language
from app.nlp.normalizer import normalize
from app.nlp.tokenizer import TokenStream


def keys(findings):
    return {f.key for f in findings}


class TestNormalizer:
    def test_armenian_inword_question_mark_removed(self):
        assert normalize("Գլուխդ ցավո՞ւմ է") == "գլուխդ ցավում է"

    def test_armenian_full_stop_and_comma(self):
        assert normalize("Ցավում է։ Այո՝ շատ") == "ցավում է. այո, շատ"

    def test_russian_yo_and_stress(self):
        assert normalize("Тошнит, ЖЖЁТ, боли́т") == "тошнит, жжет, болит"

    def test_whitespace_and_apostrophes(self):
        assert normalize("  I  can’t   breathe ") == "i can't breathe"


class TestLanguageDetection:
    @pytest.mark.parametrize("text,lang", [
        ("Գլուխս ցավում է", "hy"),
        ("У меня болит голова", "ru"),
        ("I have a headache", "en"),
    ])
    def test_primary_language(self, text, lang):
        result = detect_language(text)
        assert result.primary == lang
        assert result.confidence > 0.9
        assert not result.is_mixed

    def test_code_switching_detected(self):
        result = detect_language("Գլուխս ցավում է, и температура высокая")
        assert result.is_mixed

    def test_unknown_without_letters(self):
        assert detect_language("38.5 !!!").primary == "unknown"
        assert detect_language("38.5", hint="ru").primary == "ru"


class TestTokenizer:
    def test_decimal_numbers_are_single_tokens(self):
        toks = [t.text for t in TokenStream("температура 38,5, кашель").tokens]
        assert toks == ["температура", "38,5", ",", "кашель"]

    def test_clauses(self):
        assert len(TokenStream("a b, c d. e").clauses()) == 3


class TestNegation:
    @pytest.mark.parametrize("text,concept", [
        ("no fever", "fever"),
        ("I don't have a headache", "headache"),
        ("denies chest pain", "chest_pain"),
        ("нет температуры", "fever"),
        ("температуры нет", "fever"),
        ("голова не болит", "headache"),
        ("без одышки", "dyspnea"),
        ("ջերմություն չունեմ", "fever"),
        ("առանց ջերմության", "fever"),
        ("գլուխս չի ցավում", "headache"),
        ("կրծքավանդակի ցավ չկա", "chest_pain"),
    ])
    def test_negated(self, extract, text, concept):
        result = extract(text)
        assert concept in keys(result.negated)
        assert concept not in keys(result.findings)

    @pytest.mark.parametrize("text,concept", [
        # pseudo-negations express persistence / inability, not absence
        ("the headache doesn't go away", "headache"),
        ("painkillers don't help my headache", "headache"),
        ("головная боль не проходит", "headache"),
        ("не могу дышать", "dyspnea"),
        ("գլխացավը չի անցնում", "headache"),
        ("չեմ կարողանում շնչել", "dyspnea"),
        # the negation word belongs to the symptom phrase itself
        ("he is not breathing", "respiratory_arrest"),
        ("не дышит", "respiratory_arrest"),
    ])
    def test_not_negated(self, extract, text, concept):
        assert concept in keys(extract(text).findings)

    @pytest.mark.parametrize("text,present,negated", [
        ("no fever but severe cough", "cough", "fever"),
        ("температуры нет, но сильный кашель", "cough", "fever"),
        ("ջերմություն չունեմ, բայց հազում եմ", "cough", "fever"),
    ])
    def test_scope_terminates(self, extract, text, present, negated):
        result = extract(text)
        assert present in keys(result.findings)
        assert negated in keys(result.negated)

    def test_and_terminates_scope_conservatively(self, extract):
        # ambiguity resolves towards the safer reading (symptom present)
        result = extract("no fever and chest pain")
        assert "chest_pain" in keys(result.findings)


class TestContainmentAndProximity:
    def test_word_order_freedom_russian(self, extract):
        for text in ("болит голова", "голова болит", "головная боль", "боль в голове"):
            assert "headache" in keys(extract(text).findings), text

    def test_word_order_freedom_armenian(self, extract):
        for text in ("գլուխս ցավում է", "ցավում է գլուխս", "գլխացավ"):
            assert "headache" in keys(extract(text).findings), text

    def test_specific_phrase_suppresses_contained_concept(self, extract):
        result = extract("нос не дышит")
        assert keys(result.findings) == {"nasal_congestion"}

    def test_vaginal_bleeding_is_not_generic_bleeding(self, extract):
        assert keys(extract("vaginal bleeding").findings) == {"vaginal_bleeding"}

    def test_dizziness_is_not_headache(self, extract):
        assert keys(extract("головокружение и боль в животе").findings) == {"dizziness", "abdominal_pain"}

    def test_proximity_does_not_cross_clause(self, extract):
        assert "chest_pain" not in keys(extract("my chest is fine. my knee hurts").findings)


class TestModifiers:
    def test_severity_attaches_to_nearest(self, extract):
        result = extract("сильная головная боль и тошнота")
        by_key = {f.key: f for f in result.findings}
        assert "severe" in by_key["headache"].modifiers
        assert "severe" not in by_key["nausea"].modifiers

    def test_radiation_crosses_comma(self, extract):
        result = extract("Կուրծքս ցավում է, տալիս է ձախ ձեռքիս, քրտնում եմ")
        chest = next(f for f in result.findings if f.key == "chest_pain")
        assert "radiating" in chest.modifiers

    @pytest.mark.parametrize("text", ["sudden headache", "внезапная головная боль", "հանկարծակի գլխացավ"])
    def test_sudden_onset(self, extract, text):
        assert "sudden" in extract(text).findings[0].modifiers


class TestVitals:
    @pytest.mark.parametrize("text,expected", [
        ("temperature 39.2", 39.2),
        ("температура 38,7", 38.7),
        ("ջերմությունս 40 է", 40.0),
        ("fever of 102 F", 38.9),
        ("38.5°", 38.5),
    ])
    def test_temperature_extraction(self, extract, text, expected):
        assert extract(text).vitals.temperature_c == pytest.approx(expected, abs=0.05)

    def test_number_without_context_ignored(self, extract):
        assert extract("I am 39 and my knee hurts").vitals.temperature_c is None

    def test_measured_fever_adds_finding(self, extract):
        assert "fever" in keys(extract("градусник показал 38.9°").findings)

    def test_normal_temperature_refutes_fever(self, extract):
        result = extract("температура 36,6")
        assert "fever" in keys(result.negated)


class TestDemographics:
    @pytest.mark.parametrize("text,age", [
        ("I'm 72 years old", 72),
        ("my 80-year-old grandmother", 80),
        ("мне 45 лет", 45),
        ("67-летний мужчина", 67),
        ("78 տարեկան եմ", 78),
        ("6 month old baby", 0.5),
        ("3 ամսական երեխա", 0.25),
        ("newborn", 0.5),
        # Short forms parents actually type, without "old" or the dative case.
        ("Ребёнок 3 месяца, температура 39", 0.25),
        ("Малыш, 2 мес, температура 38.5", 0.17),
        ("Дочь 5 лет, температура 40", 5),
        ("baby 2 months, fever 38.5", 0.17),
        # Russian possessive "у + genitive": the held-out failure ho_neonate_fever (ru), fixed in lexicon 2.2.0.
        ("У нашей дочки 7 недель, кашляет", 0.13),
        ("у сына 4 месяца сыпь", 0.33),
        ("my son is 2 months and has a fever", 0.17),
        ("Baby, 3 weeks, not feeding", 0.06),
    ])
    def test_age_inference(self, extract, text, age):
        assert extract(text).demographics.age_years == pytest.approx(age, abs=0.01)

    @pytest.mark.parametrize("text", [
        "back pain for 2 years",
        "болит 2 года",
        "I am 20 weeks pregnant",
        "30 շաբաթական հղի եմ",
        "my son 2 months ago broke his arm",
        "сын 2 месяца назад упал",
        "my daughter 3 weeks ago had a cold",
        "у дочки 3 недели назад был насморк",
    ])
    def test_durations_and_gestation_are_not_age(self, extract, text):
        assert extract(text).demographics.age_years is None

    @pytest.mark.parametrize("text,pregnant", [
        ("I am pregnant", True), ("я беременна", True), ("հղի եմ", True),
        ("I am not pregnant", False), ("не беременна", False), ("հղի չեմ", False),
    ])
    def test_pregnancy(self, extract, text, pregnant):
        assert extract(text).demographics.pregnant is pregnant


class TestTemporality:
    """v2: past history must not drive urgency; present-time cues override (safety bias)."""

    @pytest.mark.parametrize("text", [
        "I had chest pain last year",
        "В прошлом году болела грудь",
        "Անցյալ տարի կուրծքս ցավում էր",
        "Chest pain two years ago, but today only a cough",
    ])
    def test_past_symptom_is_historical(self, extract, text):
        r = extract(text)
        assert "chest_pain" in keys(r.historical)
        assert "chest_pain" not in keys(r.findings)

    @pytest.mark.parametrize("text", [
        "Chest pain since last year",
        "Боль в груди с прошлого года",
        "Chest pain started last week and is still there",
    ])
    def test_current_cue_overrides(self, extract, text):
        r = extract(text)
        assert "chest_pain" in keys(r.findings) and not r.historical

    def test_scope_is_the_clause(self, extract):
        r = extract("Had a stroke years ago, now severe headache")
        assert "suspected_stroke" in keys(r.historical)
        assert "headache" in keys(r.findings)

    def test_measured_fever_is_never_historical(self, extract):
        assert "fever" in keys(extract("Last year I was tested, temperature 39.2").findings)


class TestSemanticGuards:
    def test_polarity_guard(self, assess):
        """v1 bug: 'եմ շնչում' (I am breathing) fuzzy-matched 'չի շնչում' (NOT breathing)."""
        r = assess("Ասթմայի նոպա, հազիվ եմ շնչում")
        assert "respiratory_arrest" not in {f.key for f in r.findings}

    def test_stopword_is_not_a_symptom(self, assess):
        assert "fever" not in {f.key for f in assess("Worst headache I have ever had").findings}

    def test_barely_is_not_cough(self, extract):
        assert "cough" not in keys(extract("հազիվ եմ քայլում").findings)

    @pytest.mark.parametrize("text", ["my hay fever is back", "сенная лихорадка", "խոտի տենդ"])
    def test_hay_fever_is_not_fever(self, assess, text):
        assert "fever" not in {f.key for f in assess(text).findings}


class TestNewContexts:
    @pytest.mark.parametrize("text", [
        "She gave birth yesterday and is bleeding heavily",
        "После родов сильное кровотечение",
        "Ծննդաբերությունից հետո ուժեղ արյունահոսություն",
    ])
    def test_postpartum_haemorrhage(self, assess, text):
        r = assess(text)
        assert r.demographics.postpartum and r.priority.level == 1
        assert "OBS_POSTPARTUM_HAEMORRHAGE_SEVERE" in {x.id for x in r.fired_rules}

    def test_seizure_ten_minutes_ago_is_not_ongoing(self, assess):
        assert assess("У сына были судороги десять минут назад").priority.level == 2
        assert assess("Судороги не прекращаются уже 10 минут").priority.level == 1

    def test_asthma_attack_is_not_a_seizure(self, extract):
        r = extract("Ասթմայի նոպա ունեմ")
        assert "wheezing" in keys(r.findings) and "seizure" not in keys(r.findings)


def test_modifier_words_are_not_fuzzy_matched(assess):
    """'սաստիկ' (severe) was fuzzy-matched as chills and stole the modifier."""
    r = assess("Հանկարծակի սաստիկ գլխացավ, կյանքիս ամենաուժեղը")
    assert {f.key for f in r.findings} == {"headache"}
    assert r.priority.level == 2


class TestNegatedLists:
    """Lexicon 2.3.0: lists negated by one cue (gaps found by the external benchmark)."""

    @pytest.mark.parametrize("text,negated", [
        ("She does not have fever, chills, nausea or vomiting.", {"fever", "chills", "nausea", "vomiting"}),
        ("Боли в животе и температуры у неё нет.", {"abdominal_pain", "fever"}),
        ("Тошноты и рвоты нет.", {"nausea", "vomiting"}),
        ("Փորացավ կամ ջերմություն չունի։", {"abdominal_pain", "fever"}),
        ("Վնասվածք կամ քերծվածք չեն եղել։", {"injury"}),
        ("Боли или слабости в ногах у него нет.", {"fatigue"}),
    ])
    def test_cue_negates_the_whole_list(self, extract, text, negated):
        r = extract(text)
        assert negated <= keys(r.negated) and not negated & keys(r.findings)

    @pytest.mark.parametrize("text,present", [
        ("Сильная боль в груди и температуры нет.", "chest_pain"),   # nominative: a separate statement
        ("I have chest pain, no fever or cough.", "chest_pain"),
        ("No fever, but cough or sore throat.", "cough"),
        ("Կրծքավանդակի ուժեղ ցավ և ջերմություն չկա։", "chest_pain"),  # «և» is not a list word
    ])
    def test_list_negation_keeps_separate_statements(self, extract, text, present):
        assert present in keys(extract(text).findings)

    def test_list_cue_must_end_the_clause(self, extract):
        assert "abdominal_pain" in keys(extract("Боли в животе или температуры нет вчера было").findings)


class TestResolvedAndRelative:
    @pytest.mark.parametrize("text", [
        "An initial fever has now gone away.",
        "Температура, которая была вначале, уже прошла.",
        "Температура спала.",
        "Ջերմությունը, որը սկզբում կար, անցել է։",
    ])
    def test_resolved_fever_is_negated(self, extract, text):
        r = extract(text)
        assert "fever" in keys(r.negated) and "fever" not in keys(r.findings)

    def test_without_negates_only_the_next_word_in_armenian(self, extract):
        r = extract("Տղաս առանց արյան լուծ ունի")
        assert "diarrhea" in keys(r.findings)


class TestHistoryScope:
    def test_main_verb_ends_history_of(self, extract):
        r = extract("A woman with a history of asthma has shortness of breath and wheezing.")
        assert {"dyspnea", "wheezing"} <= keys(r.findings)

    def test_history_of_still_marks_past(self, extract):
        r = extract("I have a history of chest pain.")
        assert "chest_pain" in keys(r.historical)


class TestNoseIsNotBreathing:
    @pytest.mark.parametrize("text", ["Нос заложен («не дышит»).", "У дочки нос заложен, совсем не дышит.",
                                      "Աղջկաս քիթը չի շնչում։"])
    def test_blocked_nose_is_not_respiratory_arrest(self, extract, text):
        r = extract(text)
        assert "nasal_congestion" in keys(r.findings) and "respiratory_arrest" not in keys(r.findings)

    @pytest.mark.parametrize("text", ["Кровь из носа, ребёнок не дышит.", "Из носа кровь и он не дышит."])
    def test_nosebleed_with_arrest_is_still_arrest(self, extract, text):
        assert "respiratory_arrest" in keys(extract(text).findings)


class TestRiskContext:
    """Document-scoped modifiers: risk stated in another sentence than the symptom."""

    @pytest.mark.parametrize("text", [
        "My leg is swollen. I came home from hospital four days ago.",
        "Нога отекла. Неделю назад меня выписали из больницы.",
        "Ոտքս ուռել է։ Վիրահատությունից հետո եմ։",
    ])
    def test_hospital_stay_marks_leg_swelling(self, extract, text):
        legs = [f for f in extract(text).findings if f.key == "leg_edema"]
        assert legs and "vte_risk" in legs[0].modifiers

    @pytest.mark.parametrize("text,risk", [
        ("I have a fever. I came back from a malaria area.", True),
        ("Температура. Вернулся из зоны малярии.", True),
        ("I have a fever. There is no malaria where I went.", False),
        ("Ջերմություն ունեմ։ Այնտեղ մալարիա չկա։", False),
    ])
    def test_malaria_mention_unless_negated(self, extract, text, risk):
        fever = next(f for f in extract(text).findings if f.key == "fever")
        assert ("malaria_risk" in fever.modifiers) is risk


class TestFalseMatchesFixed:
    def test_drugs_are_not_numbness_in_armenian(self, extract):
        assert "numbness" not in keys(extract("Թմրանյութեր չի օգտագործում").findings)

    def test_blood_spots_are_not_a_rash_in_armenian(self, extract):
        assert "rash" not in keys(extract("Կղանքի վրա արյան բծեր կան").findings)

    def test_non_bloody_diarrhoea_has_no_blood(self, extract):
        assert not {"hematochezia", "hematemesis"} & keys(extract("Non-bloody diarrhea and vomiting").findings)

    def test_watery_discharge_is_not_vaginal_bleeding(self, assess):
        assert "vaginal_bleeding" not in keys(assess("Из уха водянистые выделения").findings)


class TestNegationInsideAnotherPhrase:
    """Lexicon 2.5: «не» in «не чувствую ног» belongs to that phrase and negates nothing else."""

    def test_cue_inside_a_phrase_does_not_negate_a_neighbour(self, extract):
        r = extract("Не чувствую ног после падения с лестницы")
        assert {"numbness", "injury"} <= keys(r.findings)

    def test_a_free_cue_still_negates(self, extract):
        r = extract("Падения не было, болит колено")
        assert "injury" in keys(r.negated) and "joint_pain" in keys(r.findings)


class TestFamilyHistory:
    """Lexicon 2.5, ConText "experiencer": a relative's past illness is not the patient's."""

    @pytest.mark.parametrize("text,key", [
        ("My father died of a heart attack", "suspected_mi"),
        ("my mother had a stroke, I want to know my risk", "suspected_stroke"),
        ("Stroke runs in my family", "suspected_stroke"),
        ("У отца был инфаркт", "suspected_mi"),
        ("Մայրս ինսուլտ է տարել", "suspected_stroke"),
    ])
    def test_relative_history_is_not_current(self, extract, text, key):
        r = extract(text)
        assert key in keys(r.historical) and key not in keys(r.findings)

    @pytest.mark.parametrize("text,key", [
        ("My mother had a stroke an hour ago", "suspected_stroke"),   # current cue wins
        ("Час назад у мамы случился инсульт", "suspected_stroke"),
        ("My husband had a heart attack", "suspected_mi"),            # people book for a spouse
        ("My father had chest pain", "chest_pain"),                   # symptoms are never targets
    ])
    def test_acute_or_symptom_stays_current(self, extract, text, key):
        assert key in keys(extract(text).findings)
