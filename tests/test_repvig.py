"""RepVig benchmark (REPORT §6.16): real patients' posts with physicians' levels, frozen before the first run.

The posts are not in the repository (they belong to their authors); `python -m scripts.repvig fetch` downloads
them. These tests check the frozen protocol and the helpers always, and the texts only when they are present.
"""
from __future__ import annotations

import hashlib

import pytest

from scripts import repvig

FROZEN_SHA256 = "0ddcb51b6903fb4d5b6f5d01fc792bf5a6c1f049ebe7485cfd76c635257607f3"


def test_data_file_is_frozen():
    digest = hashlib.sha256(repvig.DATA_FILE.read_bytes()).hexdigest()
    assert digest == FROZEN_SHA256, "the RepVig file changed after its first run: write a new versioned file instead"


def test_cases_and_gold_levels():
    data, cases = repvig.load()
    assert [c["case"] for c in cases] == list(range(1, 46))
    assert {c["gold"] for c in cases} <= set(repvig.GOLD3)
    counts = {g: sum(c["gold"] == g for c in cases) for g in repvig.GOLD3}
    assert counts == {"Emergency": 2, "1-Day-Urgent": 10, "Non-Emergency": 20, "Self-care": 13}
    unavailable = [c["case"] for c in cases if c.get("unavailable")]
    assert unavailable == [38]
    for c in cases:
        assert c["url"].startswith("https://www.reddit.com/r/AskDocs/comments/")
        assert len(c["archived"]) == 14 and c["archived"].startswith("202306")
        if not c.get("unavailable"):
            assert len(c["sha256"]) == 64
    assert len(data["comparators"]) == 3


def test_blind_result_is_consistent():
    b = repvig.BLIND
    assert b["n"] == 44
    assert b["right"] == sum(b[lv][0] for lv in repvig.LEVELS)
    assert sum(b[lv][1] for lv in repvig.LEVELS) == b["n"]
    assert b["over"] + b["under"] == b["n"] - b["right"]


@pytest.mark.parametrize("text,expected", [
    ("Shin pain after run 28F", (28, "female")),
    ("(M19) burning when peeing", (19, "male")),
    ("I am 29 male I’m 5’10 250 lb", (29, "male")),
    ("Hi, F23, no meds", (23, "female")),
    ("I'm 21 years old", (None, None)),          # an apostrophe: "I'm", not "M21"
    ("I’m 5’10 and 250 lb", (None, None)),       # a height
    ("It started 10 minutes ago", (None, None)),
])
def test_age_and_sex_from_the_post(text, expected):
    assert repvig.age_sex(text) == expected


def test_post_parser_reads_title_and_body():
    html = ('<html><shreddit-post post-title="Swollen foot, no clot" author="x"></shreddit-post>'
            '<div slot="text-body"><div id="t3_x-post-rtjson-content"><p>My foot is swollen.</p>'
            '<p>It   started on Monday.</p></div></div><div slot="comments"><p>reply</p></div></html>')
    assert repvig.post_text(html) == "Swollen foot, no clot\n\nMy foot is swollen.\n\nIt started on Monday."


def test_post_parser_needs_a_title():
    with pytest.raises(ValueError):
        repvig.post_text("<html><div slot='text-body'><p>body</p></div></html>")


def test_exact_interval():
    lo, hi = repvig.clopper_pearson(0, 10)
    assert lo == 0.0 and hi == pytest.approx(0.3085, abs=1e-3)
    lo, hi = repvig.clopper_pearson(18, 44)
    assert lo == pytest.approx(0.263, abs=2e-3) and hi == pytest.approx(0.568, abs=2e-3)


def test_run_on_fetched_posts():
    _, cases = repvig.load()
    cases = [c for c in cases if not c.get("unavailable")]
    if not all(repvig.text_path(c).exists() for c in cases):
        pytest.skip("RepVig posts not fetched (python -m scripts.repvig fetch)")
    out, _kb = repvig.run_cases(cases)       # also checks every text against its frozen hash
    assert len(out) == 44
    emergencies = [o for o in out if o.gold == "emergency"]
    assert all(o.level <= 2 for o in emergencies), "a physician-labelled emergency lost its interception"
