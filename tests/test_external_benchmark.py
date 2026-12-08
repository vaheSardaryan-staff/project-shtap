"""Guards for the external benchmark (45 published vignettes, scripts/external_benchmark.py).

These tests check the data and the protocol, never the engine's score: the benchmark is run once and reported,
not used as a target.
"""
import hashlib
from collections import Counter
from pathlib import Path

import yaml

from scripts import external_benchmark as bench

DATA = Path(__file__).parent / "data"
FILE = DATA / "external_semigran45.yaml"
EXTERNAL_SHA256 = "d566e34c49008f055ebd26aaf74b8014da9e2902082754426fc0d41fa60462b2"
CORPUS = yaml.safe_load(FILE.read_text(encoding="utf-8"))
CASES = CORPUS["cases"]


def test_external_corpus_is_frozen():
    """Editing the external set after seeing results would invalidate the benchmark."""
    digest = hashlib.sha256(FILE.read_bytes()).hexdigest()
    assert digest == EXTERNAL_SHA256, "external_semigran45.yaml changed: add a new versioned file instead"


def test_45_vignettes_15_per_gold_level_in_three_languages():
    assert [c["vignette"] for c in CASES] == list(range(1, 46))
    assert Counter(c["gold"] for c in CASES) == {"emergency": 15, "non_emergency": 15, "self_care": 15}
    assert len({c["id"] for c in CASES}) == 45
    for c in CASES:
        assert all(c["texts"][lang].strip() for lang in ("en", "ru", "hy")), c["id"]
        assert set(c["patient"]) == {"age_years", "sex"}, "protocol: only age and sex go in the form"


def test_mapping_in_the_file_is_the_one_the_script_uses():
    assert {int(k[1]): v for k, v in CORPUS["mapping"].items()} == bench.MAPPING


def test_comparator_totals_match_the_published_datasets():
    apps = sum(sum(c["comparators"]["apps_2020"].values()) for c in CASES)
    lay = sum(sum(c["comparators"]["laypeople"].values()) for c in CASES)
    assert apps == 796       # 22 apps, Zenodo 6054093
    assert lay == 4095       # 91 participants x 45 vignettes, Zenodo 4454538


def test_external_texts_are_not_in_any_development_corpus():
    external = {t.lower() for c in CASES for t in c["texts"].values()}
    dev = set()
    for name in ("cross_lingual_cases.yaml", "dev_probe_cases.yaml", "adversarial_cases.yaml"):
        dev |= {t.lower() for sc in yaml.safe_load((DATA / name).read_text(encoding="utf-8"))["scenarios"]
                for t in sc["texts"].values()}
    probes = yaml.safe_load((DATA / "semantic_probes.yaml").read_text(encoding="utf-8"))
    dev |= {p["text"].lower() for p in probes["positives"] + probes["negatives"]}
    assert not external & dev


def test_report_runs_and_states_the_protocol():
    text = bench.main(["--no-transformer"])
    assert "## Protocol (fixed before the first run)" in text
    assert "P1–P2 → emergency" in text
    assert "22 symptom checker apps, 2020" in text
