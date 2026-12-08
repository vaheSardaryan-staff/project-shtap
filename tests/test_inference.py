"""Rule inference engine and end-to-end triage semantics."""
from __future__ import annotations

import pytest

from app.engine.inference import InferenceEngine, PatientContext
from app.nlp.extractor import Finding, Mention


def finding(kb, key, *modifiers, kind="phrase", conf=0.95):
    mention = Mention(key, 0, 1, 0, 0, "test", "en", kind, conf, text=key)
    return Finding(kb.ontology.get(key), [mention], False, set(modifiers))


@pytest.fixture(scope="module")
def engine(kb):
    return InferenceEngine(kb.rules)


class TestScoring:
    def test_no_findings_is_lowest_level(self, engine):
        result = engine.evaluate([], PatientContext())
        assert result.level.level == 5 and result.score == 0

    def test_single_finding_uses_weight(self, kb, engine):
        result = engine.evaluate([finding(kb, "headache")], PatientContext())
        assert result.score == kb.rules.concept_weights["headache"]
        assert result.dominant_finding == "headache"

    def test_modifiers_adjust_score(self, kb, engine):
        base = engine.evaluate([finding(kb, "headache")], PatientContext()).score
        severe = engine.evaluate([finding(kb, "headache", "severe")], PatientContext()).score
        mild = engine.evaluate([finding(kb, "headache", "mild")], PatientContext()).score
        assert mild < base < severe

    def test_burden_is_capped(self, kb, engine):
        many = [finding(kb, k) for k in ("cough", "sore_throat", "runny_nose", "fatigue",
                                         "myalgia", "nasal_congestion", "chills", "joint_pain")]
        result = engine.evaluate(many, PatientContext())
        burden = sum(c.points for c in result.components if c.component == "burden")
        assert 0 < burden <= kb.rules.burden_cap

    def test_score_is_clamped(self, kb, engine):
        result = engine.evaluate([finding(kb, k, "severe") for k in
                                  ("respiratory_arrest", "unconscious", "cyanosis")], PatientContext())
        assert result.score == 100

    def test_semantic_findings_are_down_weighted(self, kb, engine):
        lex = engine.evaluate([finding(kb, "dyspnea")], PatientContext()).score
        sem = engine.evaluate([finding(kb, "dyspnea", kind="semantic", conf=0.7)], PatientContext()).score
        assert sem < lex

    def test_breakdown_explains_score(self, kb, engine):
        result = engine.evaluate([finding(kb, "chest_pain"), finding(kb, "sweating")],
                                 PatientContext(age_years=60))
        refs = {c.reference for c in result.components}
        assert {"chest_pain", "sweating", "multi_symptom", "CARDIO_ACS_SUSPECTED"} <= refs


class TestSafetyFloors:
    def test_floor_only_raises_urgency(self, kb, engine):
        # chest pain alone in a 20-year-old: score-based P3
        young = engine.evaluate([finding(kb, "chest_pain")], PatientContext(age_years=20))
        older = engine.evaluate([finding(kb, "chest_pain")], PatientContext(age_years=50))
        assert young.level.level == 3 and not young.raised_by_rule
        assert older.level.level == 2 and older.raised_by_rule
        assert older.score >= kb.rules.level(2).min_score

    def test_red_flag_overrides_mild_modifier(self, kb, engine):
        result = engine.evaluate([finding(kb, "cyanosis", "mild")], PatientContext())
        assert result.level.level == 1

    @pytest.mark.parametrize("key", ["respiratory_arrest", "unconscious", "anaphylaxis"])
    def test_absolute_red_flags(self, kb, engine, key):
        assert engine.evaluate([finding(kb, key)], PatientContext()).level.level == 1


class TestDemographicRules:
    def test_infant_fever(self, kb, engine):
        adult = engine.evaluate([finding(kb, "fever")], PatientContext(age_years=30))
        infant = engine.evaluate([finding(kb, "fever")], PatientContext(age_years=0.1))
        assert adult.level.level == 4
        assert infant.level.level == 2
        assert "PED_FEVER_UNDER_3M" in {r.id for r in infant.fired_rules}

    def test_age_bands_are_exclusive(self, kb, engine):
        r70 = {r.id for r in engine.evaluate([finding(kb, "cough")], PatientContext(age_years=70)).fired_rules}
        r85 = {r.id for r in engine.evaluate([finding(kb, "cough")], PatientContext(age_years=85)).fired_rules}
        assert "GER_AGE_65" in r70 and "GER_AGE_80" not in r70
        assert "GER_AGE_80" in r85 and "GER_AGE_65" not in r85

    def test_unknown_age_never_matches_age_rules(self, kb, engine):
        result = engine.evaluate([finding(kb, "fever")], PatientContext(age_years=None))
        assert not any(r.rule.category == "demographic" for r in result.fired_rules)

    def test_pregnancy_rules(self, kb, engine):
        f = [finding(kb, "abdominal_pain")]
        assert engine.evaluate(f, PatientContext(pregnant=False)).level.level == 3
        assert engine.evaluate(f, PatientContext(pregnant=True)).level.level == 2

    def test_comorbidity_rules(self, kb, engine):
        f = [finding(kb, "chest_pain")]
        ctx = PatientContext(age_years=25, comorbidities=frozenset({"diabetes"}))
        result = engine.evaluate(f, ctx)
        assert "CARDIO_CHEST_PAIN_COMORBID" in {r.id for r in result.fired_rules}
        assert result.level.level == 2

    def test_fired_rules_name_the_patient_details_they_used(self, kb, engine):
        """So the result can say which details changed it (a user thought the conditions were ignored)."""
        ctx = PatientContext(age_years=58, pregnant=True, comorbidities=frozenset({"diabetes", "asthma"}))
        fired = {r.id: r.patient_factors for r in engine.evaluate([finding(kb, "chest_pain")], ctx).fired_rules}
        assert fired["CARDIO_CHEST_PAIN_COMORBID"] == ("diabetes",)          # only the matching comorbidity
        assert fired["CARDIO_CHEST_PAIN_ADULT"] == ("age",)
        pregnant = engine.evaluate([finding(kb, "abdominal_pain")], PatientContext(pregnant=True)).fired_rules
        assert [r.patient_factors for r in pregnant if r.id == "OBS_BLEEDING_OR_PAIN"] == [("pregnant",)]
        plain = engine.evaluate([finding(kb, "chest_pain"), finding(kb, "dyspnea")], PatientContext()).fired_rules
        assert all(r.patient_factors == () for r in plain)                   # symptom-only rules use no details

    def test_context_rules_share_capped_budget(self, kb, engine):
        """Age band + elderly-fever + high-fever must not stack into P1 on their own."""
        f = [finding(kb, "headache"), finding(kb, "fever"), finding(kb, "dyspnea")]
        result = engine.evaluate(f, PatientContext(age_years=70, temperature_c=39.6))
        fired = {r.id for r in result.fired_rules}
        assert {"GER_AGE_65", "INF_HIGH_FEVER", "INF_FEVER_ELDERLY_DYSPNEA"} <= fired
        context_points = sum(c.points for c in result.components
                             if c.component == "rule" and kb.rules.rule(c.reference).category
                             in ("demographic", "vital"))
        assert context_points <= kb.rules.context_add_cap
        assert result.level.level == 2  # floor from INF_FEVER_ELDERLY_DYSPNEA still applies

    def test_temperature_rules(self, kb, engine):
        f = [finding(kb, "fever")]
        assert engine.evaluate(f, PatientContext(temperature_c=38.2)).level.level == 4
        assert engine.evaluate(f, PatientContext(temperature_c=39.7)).level.level == 3
        assert engine.evaluate(f, PatientContext(temperature_c=41.2)).level.level == 2


class TestSnomedSubsumptionRules:
    """GI_BLEED_SHOCK_SIGNS is written as '<< 131148009 |Bleeding|': haemoptysis is covered because the
    release files it under Bleeding, not because someone listed it."""

    @pytest.mark.parametrize("text", [
        "I'm coughing up blood and I fainted",
        "Кашляю кровью и упал в обморок",
        "Արյունով հազում եմ, ուշագնաց եղա",
    ])
    def test_bleeding_descendant_with_shock_sign_is_p1(self, assess, text):
        result = assess(text)
        assert result.priority.level == 1
        assert "GI_BLEED_SHOCK_SIGNS" in {r.id for r in result.fired_rules}

    def test_bleeding_without_shock_sign_stays_lower(self, assess):
        assert assess("coughing up a little blood").priority.level == 3


class TestEndToEnd:
    def test_request_demographics_override_text(self, assess):
        result = assess("I'm 30 and have chest pain", age_years=60)
        assert result.demographics.age_years == 60
        assert result.demographics.sources["age_years"] == "request"

    def test_text_demographics_used_when_missing(self, assess):
        result = assess("I'm 60 and have chest pain")
        assert result.demographics.age_years == 60
        assert result.priority.level == 2

    def test_pregnancy_from_text_implies_female(self, assess):
        result = assess("я беременна, болит живот")
        assert result.demographics.pregnant and result.demographics.sex == "female"
        assert "OBSTETRIC_PATHWAY" in result.flags

    def test_response_language_follows_input(self, assess):
        assert "скорую" in assess("Бабушка не дышит").recommendation
        assert "շտապ օգնություն" in assess("Տատիկս չի շնչում").recommendation
        assert "ambulance" in assess("Grandma is not breathing").recommendation

    def test_language_hint_overrides_response_language(self, service):
        from app.domain.triage import TriageInput
        result = service.assess(TriageInput(text="chest pain", language="hy"))
        assert result.language.detected == "en"
        assert result.language.response_language == "hy"
        assert result.findings[0].term == "Կրծքավանդակի ցավ"

    def test_typo_handled_by_semantic_layer_with_review(self, assess):
        result = assess("shortnes of breth when walking")
        dyspnea = next(f for f in result.findings if f.key == "dyspnea")
        assert dyspnea.source == "semantic"
        assert result.requires_human_review

    def test_code_switching(self, assess):
        result = assess("Գլուխս ցավում է, и температура 39,6")
        assert {"headache", "fever"} <= {f.key for f in result.findings}
        assert result.language.mixed
        assert result.vitals["temperature_c"] == 39.6

    def test_versions_and_disclaimer(self, assess):
        result = assess("cough")
        assert {"ontology", "lexicon", "rules", "semantic_backend"} <= set(result.versions)
        assert "decision-support" in result.disclaimer


class TestConflictingDetails:
    """Details that cannot all be true are flagged and checked by a nurse; the urgent reading is kept."""

    @pytest.mark.parametrize("text,fields,conflict", [
        ("I gave birth two weeks ago and I am bleeding heavily", {"sex": "male"}, "male_postpartum"),   # form vs text
        ("Я беременна, болит живот", {"sex": "male"}, "male_pregnant"),
        ("I have abdominal pain", {"pregnant": True, "postpartum": True}, "pregnant_and_postpartum"),
        ("I have abdominal pain", {"pregnant": True, "age_years": 5}, "age_pregnancy"),
        ("I have abdominal pain", {"postpartum": True, "age_years": 75}, "age_pregnancy"),
    ])
    def test_flagged_and_held_for_review(self, assess, text, fields, conflict):
        result = assess(text, **fields)
        assert conflict in result.demographics.conflicts
        assert result.requires_human_review and "conflicting_patient_details" in result.review_reasons

    def test_the_urgent_reading_is_kept(self, assess):
        result = assess("I gave birth two weeks ago and I am bleeding heavily", sex="male")
        assert result.demographics.postpartum and result.priority.level == 1
        assert "contradict each other" in result.recommendation                  # not "could not be interpreted"

    def test_consistent_details_are_not_flagged(self, assess):
        result = assess("I have abdominal pain", pregnant=True, sex="female", age_years=30)
        assert result.demographics.conflicts == [] and not result.requires_human_review

