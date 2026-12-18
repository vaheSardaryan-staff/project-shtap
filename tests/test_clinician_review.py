"""The clinician review kit (scripts/clinician_review.py): blind sheets, the code key and the scoring."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Dict, Optional

import pytest

from scripts import clinician_review as cr

CASE_ROW = re.compile(r'<tr class="case".*?</tr>', re.S)


@pytest.fixture(scope="module")
def heldout() -> cr.Heldout:
    return cr.load_heldout()


@pytest.fixture(scope="module")
def kit(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("kit")
    cr.write_kit(out)
    return out


@pytest.fixture(scope="module")
def key(heldout) -> Dict[str, str]:
    return cr.make_key(s.id for s in heldout.scenarios)


def sheet(kit: Path, lang: str) -> str:
    return (kit / f"rating-sheet-{lang}.html").read_text(encoding="utf-8")


def write_ratings(path: Path, levels: Dict[str, Optional[int]], comments: Optional[Dict[str, str]] = None) -> Path:
    comments = comments or {}
    rows = ["code,level,comment"] + [f"{c},{'' if lv is None else lv},{comments.get(c, '')}" for c, lv in levels.items()]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


# --------------------------------------------------------------------------- sheets
@pytest.mark.parametrize("lang", cr.LANGS)
def test_each_sheet_has_one_block_per_vignette_in_its_language(kit, heldout, key, lang):
    page = sheet(kit, lang)
    assert len(CASE_ROW.findall(page)) == len(heldout.scenarios) == 25
    assert re.findall(r'<tr class="case" id="(C\d\d)"', page) == list(key) == [f"C{i:02d}" for i in range(1, 26)]
    for s in heldout.scenarios:
        assert page.count(html.escape(s.texts[lang])) == 1


@pytest.mark.parametrize("lang", cr.LANGS)
def test_no_scenario_id_or_author_level_leaks_into_a_sheet(kit, heldout, key, lang):
    page = sheet(kit, lang)
    assert "ho_" not in page
    assert not [s.id for s in heldout.scenarios if s.id in page]
    # Every case block is the same markup apart from its code and text, so nothing per case (a class, a data
    # attribute, a pre-filled box) can carry the author's level.
    by_id = heldout.by_id
    blocks = {row.replace(code, "CODE").replace(html.escape(by_id[key[code]].texts[lang]), "TEXT")
              for row, code in zip(CASE_ROW.findall(page), key, strict=True)}
    assert len(blocks) == 1
    # The YAML lists the vignettes by level; the sheet order must not.
    order = [by_id[sid].level for sid in key.values()]
    assert order != sorted(order) and order != sorted(order, reverse=True)


@pytest.mark.parametrize("lang", cr.LANGS)
def test_sheets_are_self_contained_and_printable(kit, lang):
    page = sheet(kit, lang)
    assert f'<html lang="{lang}">' in page
    for external in ("<script", "src=", "href=", "@import", "url(", "http", "<link", "<img"):
        assert external not in page
    assert "@page { size: A4" in page and "break-before: page" in page


def test_part_b_lists_exactly_the_red_flag_rules_read_from_the_rule_table(kit):
    import yaml

    rules = yaml.safe_load(cr.RULES.read_text(encoding="utf-8"))["rules"]
    red = [r["id"] for r in rules if r.get("category") == "red_flag"]
    other = [r["id"] for r in rules if r.get("category") != "red_flag"]
    assert red
    for lang in cr.LANGS:
        page = sheet(kit, lang)
        assert re.findall(r'<div class="rule-id">([A-Z0-9_]+)</div>', page) == red
        assert not [i for i in other if f">{i}<" in page]
    template = (kit / "rules-template.csv").read_text(encoding="utf-8").splitlines()
    assert template[0] == "rule_id,agree,suggested_floor,comment"
    assert [line.split(",")[0] for line in template[1:]] == red


def test_ratings_template_has_every_code_and_no_level(kit, key):
    lines = (kit / "ratings-template.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "code,level,comment"
    assert lines[1:] == [f"{c},," for c in key]


def test_sheet_waiting_times_match_the_app():
    cr.load_rules()  # raises KitError if inference_rules.yaml changed the levels' waiting times


def test_key_round_trips(kit, heldout, key):
    stored = json.loads((kit / "key.json").read_text(encoding="utf-8"))
    assert stored["codes"] == key == cr.make_key(reversed([s.id for s in heldout.scenarios]))
    assert sorted(key.values()) == sorted(s.id for s in heldout.scenarios)
    assert list(key.values()) != sorted(key.values())
    assert cr.load_key(kit, heldout) == key


def test_a_key_that_does_not_match_the_data_is_refused(kit, heldout, tmp_path):
    doc = json.loads((kit / "key.json").read_text(encoding="utf-8"))
    codes = doc["codes"]
    codes["C01"], codes["C02"] = codes["C02"], codes["C01"]
    (tmp_path / "key.json").write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(cr.RatingsError, match="does not match"):
        cr.load_key(tmp_path, heldout)


# --------------------------------------------------------------------------- statistics
def test_weighted_kappa_matches_a_hand_computed_example():
    # Disagreement weights |i-j|/4. Observed: one pair one level apart -> (1/4)/4 = 1/16.
    # Expected: rows {1,2,3,5} x columns {1,2,4,5}, sum |i-j| = 8+6+6+8 = 28 -> (28/4)/16 = 7/16.
    # kappa = 1 - (1/16)/(7/16) = 6/7.
    assert cr.weighted_kappa([(1, 1), (2, 2), (3, 4), (5, 5)]) == pytest.approx(6 / 7)
    assert cr.weighted_kappa([(1, 1), (2, 2), (3, 3), (4, 4), (5, 5)]) == 1.0
    assert cr.weighted_kappa([(1, 5), (5, 1)]) == pytest.approx(-1.0)


def test_weighted_kappa_is_the_formula_used_in_the_evaluation_report():
    from app.domain.booking import RouteAction
    from app.domain.triage import PatientInfo
    from scripts.evaluate import Case, Outcome
    from scripts.evaluate import weighted_kappa as evaluation_kappa

    pairs = [(1, 2), (2, 2), (3, 3), (3, 5), (4, 4), (5, 4), (1, 1), (2, 3)]
    outcomes = [Outcome(Case("s", "en", e, False, "", PatientInfo()), p, RouteAction.STANDARD_BOOKING, 0.0)
                for e, p in pairs]
    assert cr.weighted_kappa(pairs) == pytest.approx(evaluation_kappa(outcomes))


def test_bootstrap_ci_is_seeded_and_withheld_for_tiny_samples():
    pairs = [(lv, lv) for lv in cr.LEVELS] * 2 + [(1, 2), (3, 4), (5, 3), (2, 2), (4, 5)]
    lo, hi = cr.bootstrap_ci(pairs) or (None, None)
    assert lo is not None and hi is not None and lo <= cr.weighted_kappa(pairs) <= hi
    assert cr.bootstrap_ci(pairs) == cr.bootstrap_ci(pairs)
    assert cr.bootstrap_ci(pairs[: cr.MIN_N_FOR_CI - 1]) is None


# --------------------------------------------------------------------------- scoring
def test_ratings_equal_to_the_author_labels_agree_perfectly(kit, heldout, key, tmp_path):
    authors = {c: heldout.by_id[sid].level for c, sid in key.items()}
    path = write_ratings(tmp_path / "ratings-authors.csv", dict(authors))
    result = cr.score([path], "hy", kit_dir=kit)
    rater = result.raters[0]
    assert rater.name == "authors"
    assert rater.vs_authors.n == 25 and rater.vs_authors.exact_rate == 1.0 and rater.vs_authors.kappa == 1.0
    assert rater.vs_authors.ci == (1.0, 1.0)
    assert rater.far_from_authors == []
    # Against Shtap the rater is the authors, so the two comparisons coincide.
    assert rater.vs_shtap == result.authors_vs_shtap
    assert set(result.shtap) == set(key) and set(result.shtap.values()) <= set(cr.LEVELS)
    report = cr.render_report(result)
    assert "## How to read this" in report and "| authors vs authors | 25 | 25/25 (100%) | 1.00 |" in report


def test_a_small_synthetic_example_gives_the_hand_computed_kappa(kit, heldout, key, tmp_path):
    authors = {c: heldout.by_id[sid].level for c, sid in key.items()}
    pick = {lv: next(c for c, a in authors.items() if a == lv) for lv in (1, 2, 4, 5)}
    # Physician vs authors: (1,1), (2,2), (3,4), (1,5) on four vignettes, the rest left blank.
    physician = {pick[1]: 1, pick[2]: 2, pick[4]: 3, pick[5]: 1}
    levels: Dict[str, Optional[int]] = {c: physician.get(c) for c in key}
    path = write_ratings(tmp_path / "ratings-dr-x.csv", levels, comments={pick[5]: "worried | not sure"})
    result = cr.score([path, write_ratings(tmp_path / "ratings-dr-y.csv", dict(authors))], "en",
                      kit_dir=kit, shtap=lambda text: 5)
    x, y = result.raters
    # Hand computation (physician values {1,1,2,3}, author values {1,2,4,5}, weights |i-j|/4):
    #   observed = (0 + 0 + 1 + 4)/4 / 4 = 5/16
    #   expected = Σ_i Σ_j |i-j|/4 / 16 = (8 + 8 + 6 + 6)/4 / 16 = 7/16
    #   kappa = 1 - 5/7 = 2/7
    assert x.vs_authors.n == 4 and x.vs_authors.exact == 2
    assert x.vs_authors.kappa == pytest.approx(2 / 7)
    assert x.vs_authors.ci is None                       # fewer than MIN_N_FOR_CI rated
    assert x.far_from_authors == [pick[5]]
    assert x.under_triage == sorted(physician)           # Shtap says P5, every rating here is more urgent
    assert result.inter_rater is not None and result.inter_rater.kappa == pytest.approx(2 / 7)
    assert y.under_triage == [c for c in key if authors[c] < 5]
    report = cr.render_report(result)
    assert "Not rated:" in report and "worried \\| not sure" in report and "not computed (n < 10)" in report


@pytest.mark.parametrize("content, message", [
    ("code,level,comment\nC01,3,\n", "missing codes"),
    ("code,level,comment\n" + "".join(f"C{i:02d},6,\n" for i in range(1, 26)), "use 1–5"),
    ("code,level,comment\n" + "".join(f"C{i:02d},urgent,\n" for i in range(1, 26)), "use 1–5"),
    ("code,level,comment\n" + "".join(f"C{i:02d},3,\n" for i in range(1, 26)) + "C99,2,\n", "unknown code 'C99'"),
    ("code,level,comment\n" + "".join(f"C{i:02d},3,\n" for i in range(1, 26)) + "C05,2,\n", "more than once"),
    ("case,urgency\nC01,3\n", "header"),
    ("code,level,comment\n" + "".join(f"C{i:02d},,\n" for i in range(1, 26)), "no levels entered"),
])
def test_invalid_ratings_are_refused_with_a_clear_message(kit, tmp_path, content, message):
    path = tmp_path / "bad.csv"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(cr.RatingsError, match=re.escape(message)):
        cr.score([path], kit_dir=kit, shtap=lambda text: 3)


def test_spreadsheet_variants_are_accepted(kit, key, tmp_path):
    """Excel writes a byte-order mark, and in some locales semicolons; P-prefixed levels are fine too."""
    rows = "".join(f"{c.lower()};P{1 + i % 5};\n" for i, c in enumerate(key))
    path = tmp_path / "excel.csv"
    path.write_text("﻿Code;Level;Comment\n" + rows, encoding="utf-8")
    ratings = cr.read_ratings(path, list(key))
    assert [r.level for r in ratings.values()] == [1 + i % 5 for i in range(25)]


def test_cli_writes_the_kit_and_the_report(tmp_path, capsys, heldout, key):
    assert cr.main(["sheets", "--out-dir", str(tmp_path / "kit")]) == 0
    authors = {c: heldout.by_id[sid].level for c, sid in key.items()}
    ratings = write_ratings(tmp_path / "ratings-r1.csv", dict(authors))
    out = tmp_path / "results.md"
    assert cr.main(["score", str(ratings), "--lang", "ru", "--kit-dir", str(tmp_path / "kit"),
                    "--out", str(out)]) == 0
    assert "r1 vs authors" in out.read_text(encoding="utf-8")
    assert "vs authors: exact 25/25 (100%)" in capsys.readouterr().out
    bad = tmp_path / "bad.csv"
    bad.write_text("code,level\nC01,9\n", encoding="utf-8")
    assert cr.main(["score", str(bad), "--kit-dir", str(tmp_path / "kit"), "--out", str(out)]) == 2
    assert "error:" in capsys.readouterr().err
