"""Integrity of the knowledge-engineering layer (ontology ↔ lexicon ↔ rules)."""
from __future__ import annotations

import shutil

import pytest
import yaml

from app.knowledge import DATA_DIR, load_knowledge_base
from app.knowledge.lexicon import LexiconError, ProximityMatcher
from app.knowledge.ontology import SUPPORTED_LANGUAGES, OntologyError, is_valid_concept_id, verhoeff_valid
from app.knowledge.rules import RuleBaseError


class TestSnomedIdentifiers:
    @pytest.mark.parametrize("sctid", ["404684003", "29857009", "386661006", "25064002", "22298006",
                                       "154091000119106"])   # long format: namespace 1000119, partition 10
    def test_known_valid_ids(self, sctid):
        assert is_valid_concept_id(sctid)

    @pytest.mark.parametrize("sctid", ["29857008", "386661007", "123", "0404684003", "29857019", "154091000119110"])
    def test_invalid_ids_rejected(self, sctid):
        # wrong check digit / too short / leading zero / description partition / long-format description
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


class TestSnomedHierarchy:
    """IS-A hierarchy extracted from the International Edition by scripts/snomed_sync.py."""

    def test_extracted_from_the_international_edition(self, kb):
        assert kb.ontology.hierarchy is not None
        assert kb.ontology.hierarchy.edition.startswith("http://snomed.info/sct/900000000000207008/version/")

    def test_every_concept_matches_the_release_and_sits_under_clinical_finding(self, kb):
        h = kb.ontology.hierarchy
        items = [(c.sctid, c.fsn) for c in kb.ontology.concepts]
        items += [(c.sctid, c.fsn) for c in kb.ontology.comorbidities.values()]
        for sctid, fsn in items:
            assert h.concepts[sctid].fsn == fsn
            assert "404684003" in h.concepts[sctid].ancestors       # Clinical finding
            assert "138875005" in h.concepts[sctid].ancestors       # SNOMED CT Concept (top)
            assert all(is_valid_concept_id(a) for a in h.concepts[sctid].ancestors)

    def test_closure_is_transitive(self, kb):
        onto = kb.ontology
        for concept in onto.concepts:
            for anc in onto.ancestors(concept.key):
                inner = onto.find(anc)
                if inner is not None:
                    assert set(onto.ancestors(inner.key)) <= set(onto.ancestors(concept.key)), (concept.key, anc)

    def test_subsumption(self, kb):
        onto = kb.ontology
        assert onto.is_a("chest_pain", "22253000")                  # Chest pain IS-A Pain
        assert onto.is_a("hemoptysis", "131148009")                 # Hemoptysis IS-A Bleeding
        assert onto.is_a("bleeding", "131148009")                   # self
        assert not onto.is_a("chest_pain", "131148009")
        assert ("301366005", "Pain of truncal structure") in onto.parents("chest_pain")

    def test_ecl_expansion(self, kb):
        onto = kb.ontology
        bleeding = set(onto.expand("<< 131148009 |Bleeding|"))
        assert {"bleeding", "hemoptysis", "hematemesis", "vaginal_bleeding"} <= bleeding
        assert "chest_pain" not in bleeding
        assert set(onto.expand("< 131148009")) == bleeding - {"bleeding"}

    @pytest.mark.parametrize("constraint, error", [
        ("<< 131148009 |Pain|", "not |Pain|"),               # term must match the release
        ("<< 106063007 |Cardiovascular finding|  OR x", "Unsupported"),
        ("<< 999999999999", "neither in the subset"),
        ("< 29857009", "matches no concept"),                # Chest pain has no descendant in the subset
    ])
    def test_bad_constraints_fail_fast(self, kb, constraint, error):
        with pytest.raises(OntologyError, match=error):
            kb.ontology.expand(constraint)

    def test_rules_use_subsumption(self, kb):
        rule = kb.rules.rule("BLEED_SHOCK_SIGNS")
        assert rule.when.constraints == ("<< 131148009 |Bleeding|", "<< 3006004 |Disturbance of consciousness|")
        bleeding, shock = rule.when.any_groups
        assert {"hemoptysis", "hematemesis", "melena", "vaginal_bleeding", "epistaxis"} <= set(bleeding)
        assert {"syncope", "drowsiness", "unconscious", "confusion"} <= set(shock)

    def test_fsn_drift_fails_fast(self, tmp_path):
        for f in DATA_DIR.iterdir():
            shutil.copy(f, tmp_path / f.name)
        path = tmp_path / "snomed_ct_subset.yaml"
        path.write_text(path.read_text(encoding="utf-8").replace("Chest pain (finding)", "Chest ache (finding)"),
                        encoding="utf-8")
        with pytest.raises(OntologyError, match="differs from the release"):
            load_knowledge_base(tmp_path)


class TestLexicon:
    def test_every_concept_has_matchers_in_every_language(self, kb):
        for concept in kb.ontology.concepts:
            langs = {m.lang for m in kb.lexicon.matchers if m.concept_key == concept.key}
            assert langs == set(SUPPORTED_LANGUAGES), concept.key

    def test_proximity_matchers_present(self, kb):
        assert any(isinstance(m, ProximityMatcher) for m in kb.lexicon.matchers)

    def test_exemplars_cover_all_concepts(self, kb):
        assert set(kb.lexicon.exemplars) == {c.key for c in kb.ontology.concepts}

    def test_unknown_family_history_target_fails_fast(self, tmp_path):
        for f in DATA_DIR.iterdir():
            shutil.copy(f, tmp_path / f.name)
        path = tmp_path / "lexicon.yaml"
        path.write_text(path.read_text(encoding="utf-8").replace(
            "relative_targets: [suspected_mi, suspected_stroke]", "relative_targets: [suspected_mi, heart_atack]"),
            encoding="utf-8")
        with pytest.raises(LexiconError, match="relative target"):
            load_knowledge_base(tmp_path)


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

    def test_snomed_constraint_not_allowed_in_all(self, tmp_path):
        def mutate(d):
            d["rules"][0]["when"] = {"all": ["<< 131148009 |Bleeding|"]}
        with pytest.raises(RuleBaseError, match="not allowed in 'all'"):
            load_knowledge_base(self._broken_copy(tmp_path, mutate))

    def test_unknown_condition_key_fails_fast(self, tmp_path):
        def mutate(d):
            d["rules"][0]["when"]["blood_type"] = "A"
        with pytest.raises(RuleBaseError, match="unknown condition"):
            load_knowledge_base(self._broken_copy(tmp_path, mutate))
