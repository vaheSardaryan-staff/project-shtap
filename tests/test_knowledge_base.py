"""Integrity of the knowledge-engineering layer (ontology ↔ lexicon ↔ rules)."""
from __future__ import annotations

import shutil

import pytest
import yaml

from app.knowledge import DATA_DIR, load_knowledge_base
from app.knowledge.ontology import SUPPORTED_LANGUAGES, is_valid_concept_id, verhoeff_valid
from app.knowledge.lexicon import ProximityMatcher
from app.knowledge.rules import RuleBaseError


class TestSnomedIdentifiers:
    @pytest.mark.parametrize("sctid", ["404684003", "29857009", "386661006", "25064002", "22298006"])
    def test_known_valid_ids(self, sctid):
        assert is_valid_concept_id(sctid)

    @pytest.mark.parametrize("sctid", ["29857008", "386661007", "123", "0404684003", "29857019"])
    def test_invalid_ids_rejected(self, sctid):
        # wrong check digit / too short / leading zero / description partition
        assert not is_valid_concept_id(sctid)

    def test_verhoeff_rejects_non_digits(self):
        assert not verhoeff_valid("12a4")

    def test_every_concept_id_is_valid(self, kb):
        for concept in kb.ontology.concepts:
            assert is_valid_concept_id(concept.sctid), concept.key
        for comorbidity in kb.ontology.comorbidities.values():
            assert is_valid_concept_id(comorbidity.sctid), comorbidity.key


class TestOntology:
    def test_lookup_by_key_and_sctid(self, kb):
        by_key = kb.ontology.get("chest_pain")
        by_id = kb.ontology.get("29857009")
        assert by_key is by_id
        assert by_key.semantic_tag == "finding"
        assert by_key.preferred_term == "Chest pain"

    def test_terms_in_all_languages(self, kb):
        for concept in kb.ontology.concepts:
            for lang in SUPPORTED_LANGUAGES:
                assert concept.term(lang), (concept.key, lang)

    def test_unknown_concept(self, kb):
        assert kb.ontology.find("not_a_concept") is None
        with pytest.raises(KeyError):
            kb.ontology.get("999999999")


class TestLexicon:
    def test_every_concept_has_matchers_in_every_language(self, kb):
        for concept in kb.ontology.concepts:
            langs = {m.lang for m in kb.lexicon.matchers if m.concept_key == concept.key}
            assert langs == set(SUPPORTED_LANGUAGES), concept.key

    def test_proximity_matchers_present(self, kb):
        assert any(isinstance(m, ProximityMatcher) for m in kb.lexicon.matchers)

    def test_exemplars_cover_all_concepts(self, kb):
        assert set(kb.lexicon.exemplars) == {c.key for c in kb.ontology.concepts}


class TestRuleBase:
    def test_every_concept_has_a_weight(self, kb):
        assert set(kb.rules.concept_weights) == {c.key for c in kb.ontology.concepts}

    def test_levels_are_monotonic(self, kb):
        scores = [lv.min_score for lv in kb.rules.levels]
        assert scores == sorted(scores, reverse=True)
        assert [lv.level for lv in kb.rules.levels] == [1, 2, 3, 4, 5]

    def test_rule_ids_unique(self, kb):
        ids = [r.id for r in kb.rules.rules]
        assert len(ids) == len(set(ids))

    def test_versions_exposed(self, kb):
        assert set(kb.versions) == {"ontology", "lexicon", "rules"}

    def _broken_copy(self, tmp_path, mutate):
        for f in DATA_DIR.iterdir():
            shutil.copy(f, tmp_path / f.name)
        path = tmp_path / "inference_rules.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        mutate(data)
        path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
        return tmp_path

    def test_unknown_concept_in_rule_fails_fast(self, tmp_path):
        def mutate(d):
            d["rules"][0]["when"] = {"any": ["imaginary_symptom"]}
        with pytest.raises(RuleBaseError, match="unknown concept"):
            load_knowledge_base(self._broken_copy(tmp_path, mutate))

    def test_duplicate_rule_id_fails_fast(self, tmp_path):
        def mutate(d):
            d["rules"].append(dict(d["rules"][0]))
        with pytest.raises(RuleBaseError, match="Duplicate"):
            load_knowledge_base(self._broken_copy(tmp_path, mutate))

    def test_unknown_condition_key_fails_fast(self, tmp_path):
        def mutate(d):
            d["rules"][0]["when"]["blood_type"] = "A"
        with pytest.raises(RuleBaseError, match="unknown condition"):
            load_knowledge_base(self._broken_copy(tmp_path, mutate))
