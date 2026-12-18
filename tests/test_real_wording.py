"""How real patients write (lexicon 2.8, REPORT §6.16).

The RepVig posts (people describing their own symptoms on Reddit) showed wording the lexicon misread. Their
texts cannot be stored here, so each fix is tested on short sentences of the same kind, together with the
look-alikes that must stay unmatched.
"""
from __future__ import annotations

import pytest

FOUND = [
    ("He is confused and doesn't know where he is", "confusion"),
    ("The left side of my body is numb", "hemiparesis"),
    ("I was stabbed in the leg", "injury"),
    ("He got an electric shock from a socket", "electrical_injury"),
    ("My lungs hurt when I breathe in", "chest_pain"),
    ("Pain inside my lungs", "chest_pain"),
    ("Weird drop in my heart rhythm every minute", "palpitations"),
    ("My heart skips a beat", "palpitations"),
    ("Diahrea for 6 weeks", "diarrhea"),
    ("I have had diarhea since Monday", "diarrhea"),
    ("A dog tooth scraped the inside of my hand", "injury"),
    ("Scratched by a cat yesterday", "injury"),
    ("I found a lump in my breast", "lump"),
    ("Weird bump in my eye socket", "lump"),
    ("Strange mass under my jaw", "lump"),
    ("No period in 4 months", "amenorrhea"),
    ("I missed my period", "amenorrhea"),
    ("Still irregular periods a year later", "irregular_periods"),
    ("My shoulder hurts when I lift my arm", "joint_pain"),
    ("Шишка на шее", "lump"),
    ("Нет месячных уже три месяца", "amenorrhea"),
    ("Нерегулярные месячные", "irregular_periods"),
    ("Դաշտանս չի եկել երկու ամիս", "amenorrhea"),
    ("Անկանոն դաշտան", "irregular_periods"),
    ("Պարանոցիս վրա գնդիկ կա", "lump"),
]

NOT_FOUND = [
    ("This has me very confused", "confusion"),
    ("I'm confused about why my shin hurts", "confusion"),
    ("The left side of my lip is numb like at the dentist", "hemiparesis"),
    ("It feels like I'm being stabbed in the side", "injury"),
    ("Like someone stabbed me with a needle", "injury"),
    ("Electric shocks in my neck and armpit", "electrical_injury"),
    ("A pain like an electric shock down my arm", "electrical_injury"),
    ("I really hope it's not anything chronic", "respiratory_arrest"),
    ("I tried everything", "fatigue"),
    ("Grasping the rail to stand up", "dyspnea"),
    ("My rough skin", "cough"),
    ("My baby bump is growing", "lump"),
    ("I bumped my head on the door", "lump"),
    ("I have period pain", "amenorrhea"),
]


@pytest.mark.parametrize("text,key", FOUND, ids=[t for t, _ in FOUND])
def test_read(assess, text, key):
    found = {f.key for f in assess(text).findings}
    assert key in found, f"{text!r}: {sorted(found)}"


@pytest.mark.parametrize("text,key", NOT_FOUND, ids=[t for t, _ in NOT_FOUND])
def test_not_misread(assess, text, key):
    found = {f.key for f in assess(text).findings}
    assert key not in found, f"{text!r}: {sorted(found)}"


def test_new_concepts_are_a_standard_booking(assess):
    """A new lump or missed periods: NHS advice is to see a GP, so P4, not urgent and not self-care."""
    for text in ("I found a lump in my neck", "No period for 3 months", "My periods are irregular"):
        assert assess(text).priority.level == 4, text


def test_dictionary_words_are_protected(extractor):
    from app.nlp.spelling import dictionary_words
    words = dictionary_words()
    assert {"tried", "grasping", "scaled", "sizing"} <= words
    assert extractor.spelling is not None
    for w in sorted(words)[:50]:
        assert extractor.spelling.candidate(w) is None, w
