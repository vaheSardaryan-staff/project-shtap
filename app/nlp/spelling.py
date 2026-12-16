"""Typo tolerance (lexicon 2.6): one-edit corrections towards the lexicon's own stems.

People type symptoms in a hurry. A third review (REPORT §6.14) swapped two letters in the longest word of
each held-out input and urgency dropped on 22 of 75, e.g. "bledeing very heavily" P1 → P5. This module
proposes corrections; the extractor (``SymptomExtractor._typo_fixes``) keeps one only if some pattern
reads the corrected word that did not read it before, then runs the whole pipeline on the corrected text
and maps every span back to what the patient typed.

Conservative by design, because a wrong correction invents a symptom:

* stems are the literal letter runs of the patterns the extractor reads (concepts, modifiers, ages and
  pregnancy, time cues, temperature words), so the vocabulary is exactly the lexicon's, in three languages;
* only words of at least 5 letters are corrected, and their first letter must match the stem;
* one edit only (Damerau 1964: most typing errors are a single insertion, deletion, substitution or
  swap of two neighbouring letters): a swap (stem of 4+ letters, also across the end of the stem) or
  one letter too many or too few (stem of 6+: with shorter stems "question" became the nausea stem
  "queas" + "tion"). A wrong letter is NOT corrected, because it too often gives another real word
  ("fewer" → "fever", "breeding" → "bleeding"), and neither is a missing last letter of the stem
  ("painting" is not "pains" + "ting");
* a word that already starts with the stem is left alone: the pattern rejected it on purpose
  (Russian «кровать», a bed, is excluded from the blood stem «кров»);
* negation words and stopwords are never corrected.
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Dict, FrozenSet, Iterable, List, Optional, Set, cast

from app.knowledge.lexicon import Lexicon, PhraseMatcher, ProximityMatcher
from app.nlp.tokenizer import TokenStream

MIN_WORD = 5
MEMO_SIZE = 50_000   # words already looked at; most words recur from one message to the next
_MISS = object()
MIN_STEM = {"swap": 4, "insert": 6, "delete": 6}

_LOOKAROUND = re.compile(r"\(\?<?[!=][^()]*\)")
_CHAR_CLASS = re.compile(r"\[[^\]]*\]")
_ESCAPE = re.compile(r"\\.")
_LETTERS = re.compile(r"[^\W\d_]{4,}")


def stems_of(patterns: Iterable[str]) -> Set[str]:
    """Literal letter runs of at least 4 letters in regex sources, without lookarounds or classes."""
    out: Set[str] = set()
    for source in patterns:
        text = _ESCAPE.sub(" ", _CHAR_CLASS.sub(" ", _LOOKAROUND.sub(" ", source)))
        out.update(m.group().lower() for m in _LETTERS.finditer(text))
    return out


def one_edit(a: str, b: str) -> Optional[str]:
    """The single edit that turns the typed ``a`` into the stem ``b``, or None.

    "swap" (two neighbouring letters), "insert" (a letter is missing from ``a``, not the stem's last),
    "delete" (``a`` has one letter too many) or "substitute" (one wrong letter).
    """
    la, lb = len(a), len(b)
    if la == lb:
        diff = [i for i in range(la) if a[i] != b[i]]
        if len(diff) == 1:
            return "substitute"
        if len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]:
            return "swap"
        return None
    if abs(la - lb) != 1:
        return None
    short, long_ = (a, b) if la < lb else (b, a)
    i = 0
    while i < len(short) and short[i] == long_[i]:
        i += 1
    if short[i:] != long_[i + 1:]:
        return None
    if la < lb:
        # A missing LAST letter of the stem means the word merely starts like it ("pain|ting").
        return None if i == lb - 1 else "insert"
    return "delete"


class SpellingCorrector:
    def __init__(self, lexicon: Lexicon, protected: Iterable[str] = (), extra_patterns: Iterable[str] = ()):
        sources: List[str] = list(extra_patterns)
        for m in lexicon.matchers:
            if isinstance(m, PhraseMatcher):
                sources.append(m.regex.pattern)
            elif isinstance(m, ProximityMatcher):
                sources += [m.regex_a.pattern, m.regex_b.pattern]
        self.by_initial: Dict[str, List[str]] = defaultdict(list)
        for stem in stems_of(sources):
            self.by_initial[stem[0]].append(stem)
        self.protected: FrozenSet[str] = frozenset(w.lower() for w in protected)
        self._memo: Dict[str, Optional[str]] = {}

    def candidate(self, word: str) -> Optional[str]:
        """The corrected word, if exactly one correction is possible."""
        w = word.lower()
        hit = self._memo.get(w, _MISS)   # one lookup: safe while another request thread clears the memo
        if hit is not _MISS:
            return cast(Optional[str], hit)
        if len(self._memo) >= MEMO_SIZE:
            self._memo.clear()
        self._memo[w] = fixed = self._candidate(w)
        return fixed

    def _candidate(self, w: str) -> Optional[str]:
        if len(w) < MIN_WORD or not w.isalpha() or w in self.protected:
            return None
        found: Dict[str, int] = {}   # corrected word → length of the stem it goes through
        for stem in self.by_initial.get(w[0], ()):
            if w.startswith(stem):
                continue
            k = len(stem) - 1
            if len(stem) >= MIN_STEM["swap"] and len(w) > k + 1:
                # A swap across the end of the stem: «сильенйшая» is «сильн» + «ейшая» with «н»/«е» swapped.
                swapped = w[:k] + w[k + 1] + w[k] + w[k + 2:]
                if swapped.startswith(stem):
                    found[swapped] = max(found.get(swapped, 0), len(stem))
            for cut in (len(stem) - 1, len(stem), len(stem) + 1):
                if not 0 < cut <= len(w):
                    continue
                edit = one_edit(w[:cut], stem)
                if edit in MIN_STEM and len(stem) >= MIN_STEM[edit]:
                    fixed = stem + w[cut:]
                    found[fixed] = max(found.get(fixed, 0), len(stem))
        if not found:
            return None
        # Prefer a correction of the same length as the typed word (a swap), then the longest stem;
        # give up when two different words tie.
        def rank(f: str):
            return (-abs(len(f) - len(w)), found[f])
        best = max(found, key=rank)
        rivals = [f for f in found if f != best and rank(f) == rank(best)]
        return None if rivals else best

    def corrections(self, stream: TokenStream, covered: Set[int]) -> Dict[int, str]:
        """Token index → corrected word, for words no matcher has read."""
        out: Dict[int, str] = {}
        for tok in stream.tokens:
            if tok.index in covered or tok.is_punct:
                continue
            fixed = self.candidate(tok.text)
            if fixed is not None:
                out[tok.index] = fixed
        return out
