"""Armenian and Russian typed in Latin letters ("glukhs cavum e", "golova bolit").

Script detection alone calls any Latin text English. Shtap does not guess the language from word lists.
Instead ``LatinReader`` reads Latin text three ways:

* as English, unchanged;
* as Armenian, transliterated back to Armenian letters;
* as Russian, transliterated back to Cyrillic;

and keeps the reading in which the clinical lexicon recognises the most findings. A romanized reading
must first look more like its language than the text looks like English, judged by letter-pair
statistics learned from the lexicon's own text, and a tie in findings goes to the most typical spelling.
The knowledge base decides at every step, so there is nothing extra to maintain (see ``LatinReader``).

Romanization is not standardised: "c" may stand for ց or ծ, "x" for խ or ղ, "t" for տ or թ, and Russian
soft signs are usually dropped. Transliteration picks one letter, so the lexicon used for a romanized
reading is widened to accept each letter's usual confusions (``loosen_pattern``), and whole words are
snapped to their native spelling when the lexicon knows them ("che" → չէ, "der" → դեռ).
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import Dict, Iterable, List, Optional, Pattern, Tuple

from app.knowledge import KnowledgeBase
from app.knowledge.lexicon import Lexicon, PhraseMatcher, ProximityMatcher, compile_bounded
from app.nlp.extractor import ExtractionResult, SymptomExtractor
from app.nlp.normalizer import Offsets

ROMANIZABLE = ("hy", "ru")

# ------------------------------------------------------------------ transliteration (Latin → native)
_HY_MULTI: List[Tuple[str, str]] = [
    ("dzh", "դժ"), ("ch'", "չ"), ("ts'", "ց"), ("t'", "թ"), ("p'", "փ"), ("k'", "ք"),
    ("dz", "ձ"), ("gh", "ղ"), ("kh", "խ"), ("ch", "չ"), ("sh", "շ"), ("zh", "ժ"), ("ts", "ց"), ("tz", "ց"),
    ("th", "թ"), ("ph", "փ"), ("rr", "ռ"), ("ou", "ու"), ("yu", "յու"),
]
_HY_SINGLE: Dict[str, str] = {
    "a": "ա", "b": "բ", "c": "ց", "d": "դ", "e": "ե", "f": "ֆ", "g": "գ", "h": "հ", "i": "ի", "j": "ջ", "k": "կ",
    "l": "լ", "m": "մ", "n": "ն", "o": "ո", "p": "պ", "q": "ք", "r": "ր", "s": "ս", "t": "տ", "u": "ու", "v": "վ",
    "w": "վ", "x": "խ", "y": "յ", "z": "զ", "@": "ը", "'": "",
}
_RU_MULTI: List[Tuple[str, str]] = [
    ("shch", "щ"), ("tsya", "тся"), ("sch", "щ"), ("zh", "ж"), ("kh", "х"), ("ts", "ц"), ("ch", "ч"), ("sh", "ш"),
    ("yu", "ю"), ("ju", "ю"), ("ya", "я"), ("ja", "я"), ("yo", "е"), ("jo", "е"), ("ye", "е"), ("yy", "ый"),
]
_RU_SINGLE: Dict[str, str] = {
    "a": "а", "b": "б", "c": "ц", "d": "д", "e": "е", "f": "ф", "g": "г", "h": "х", "i": "и", "j": "й", "k": "к",
    "l": "л", "m": "м", "n": "н", "o": "о", "p": "п", "q": "к", "r": "р", "s": "с", "t": "т", "u": "у", "v": "в",
    "w": "в", "x": "х", "y": "ы", "z": "з", "'": "ь",
}
_VOWELS = frozenset("aeiouy")
_LATIN_WORD = re.compile(r"[a-z'@]+")


def _hy_letter(word: str, i: int) -> Tuple[str, int]:
    """Armenian letter(s) for ``word[i:]`` and how many Latin characters they consume."""
    if i == 0:
        if word in ("e", "a"):
            return "է", 1                                   # "is"; colloquial Armenian says "a" (ա) for է
        if word.startswith("vo") and len(word) > 2:
            return "ո", 2                                   # initial ո is pronounced "vo": vorovayn → որովայն
        if word.startswith("ye"):
            return "ե", 2                                   # initial ե is pronounced "ye": yerexa → երեխա
        if word[0] == "o":
            return "օ", 1
    for latin, native in _HY_MULTI:
        if word.startswith(latin, i):
            return native, len(latin)
    ch = word[i]
    if ch == "y":
        before_ok = i == 0 or word[i - 1] not in _VOWELS
        after_ok = i + 1 == len(word) or word[i + 1] not in _VOWELS
        if before_ok and after_ok:
            return "ը", 1                                   # schwa: ynkav → ընկավ, demqy → դեմքը
    return _HY_SINGLE.get(ch, ch), 1


def _ru_letter(word: str, i: int) -> Tuple[str, int]:
    """Cyrillic letter(s) for ``word[i:]`` and how many Latin characters they consume."""
    if word.endswith("iy") and i == len(word) - 2:
        return "ий", 2                                      # -iy → -ий
    for latin, native in _RU_MULTI:
        if word.startswith(latin, i):
            return native, len(latin)
    ch = word[i]
    if ch == "y" and i > 0 and word[i - 1] in _VOWELS:
        return "й", 1                                       # moy → мой
    return _RU_SINGLE.get(ch, ch), 1


def transliterate(text: str, lang: str) -> str:
    """Latin → Armenian (``hy``) or Cyrillic (``ru``), one letter per sound; non-Latin text is kept."""
    letter = _hy_letter if lang == "hy" else _ru_letter

    def word(m: re.Match) -> str:
        w, out, i = m.group(0), [], 0
        while i < len(w):
            native, used = letter(w, i)
            out.append(native)
            i += used
        return "".join(out)

    return _LATIN_WORD.sub(word, text.lower())


# ------------------------------------------------------------------ spelling confusions
# Each pair is (letter transliteration produces, letter romanization often hides behind it).
_CONFUSABLE: Dict[str, List[Tuple[str, str]]] = {
    "hy": [("ց", "ծ"), ("չ", "ճ"), ("տ", "թ"), ("պ", "փ"), ("կ", "ք"), ("ր", "ռ"), ("ե", "է"), ("ո", "օ"),
           ("ջ", "ժ"), ("խ", "ղ")],
    "ru": [("е", "э"), ("е", "ё"), ("и", "ы"), ("и", "й")],
}
_DROPPED = {"hy": "ը", "ru": "ьъ"}           # letters romanization usually leaves out


def _classes(pairs: List[Tuple[str, str]]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for a, b in pairs:
        out[a] = out.get(a, a) + b
        out[b] = out.get(b, b) + a
    return out


_CLASSES = {lang: _classes(pairs) for lang, pairs in _CONFUSABLE.items()}
_CANON = {lang: str.maketrans({b: a for a, b in pairs} | {ch: None for ch in _DROPPED[lang]})
          for lang, pairs in _CONFUSABLE.items()}


def canonical(word: str, lang: str) -> str:
    """Spelling with every confusion collapsed, so ``canonical("ծավ") == canonical("ցավ")``."""
    word = word.lower()
    return word.translate(_CANON[lang]) if lang in _CANON else word


def loosen_pattern(pattern: str, lang: str) -> str:
    """Widen a native regex so each letter also accepts its usual romanization confusion.

    Escapes (``\\w``) are copied untouched; inside an existing ``[...]`` set the extra letters are added
    to that set; letters that romanization usually drops (Armenian ը, Russian ь/ъ) become optional.
    """
    classes, dropped = _CLASSES[lang], _DROPPED[lang]
    out: List[str] = []
    in_set = False
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "\\":
            out.append(pattern[i:i + 2])
            i += 2
            continue
        if ch == "[" and not in_set:
            in_set = True
        elif ch == "]" and in_set:
            in_set = False
        nxt = pattern[i + 1] if i + 1 < len(pattern) else ""
        if in_set and ch in classes:
            out.append(classes[ch])
        elif not in_set and ch in classes:
            out.append(f"[{classes[ch]}]")
        elif not in_set and ch in dropped and not (nxt and nxt in "*+?{"):
            out.append(f"{ch}?")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


_BOUNDED_HEAD, _BOUNDED_TAIL = r"(?<!\w)(?:", r")(?!\w)"


def _widen_bounded(rx: Pattern[str], lang: str) -> Pattern[str]:
    inner = rx.pattern
    assert inner.startswith(_BOUNDED_HEAD) and inner.endswith(_BOUNDED_TAIL), inner
    return compile_bounded(loosen_pattern(inner[len(_BOUNDED_HEAD):-len(_BOUNDED_TAIL)], lang))


def _widen_plain(rx: Pattern[str], lang: str) -> Pattern[str]:
    return re.compile(loosen_pattern(rx.pattern, lang), rx.flags)


def widen_lexicon(lexicon: Lexicon, lang: str) -> Lexicon:
    """A copy of ``lexicon`` whose ``lang`` patterns accept romanization confusions (other languages unchanged)."""
    matchers = []
    for m in lexicon.matchers:
        if m.lang != lang:
            matchers.append(m)
        elif isinstance(m, PhraseMatcher):
            matchers.append(replace(m, regex=_widen_bounded(m.regex, lang)))
        elif isinstance(m, ProximityMatcher):
            matchers.append(replace(m, regex_a=_widen_bounded(m.regex_a, lang),
                                    regex_b=_widen_bounded(m.regex_b, lang)))

    def per_lang(cues: Dict[str, List[Tuple[str, Pattern[str]]]]) -> Dict[str, List[Tuple[str, Pattern[str]]]]:
        return {name: [(lg, _widen_bounded(rx, lang) if lg == lang else rx) for lg, rx in items]
                for name, items in cues.items()}

    # Lists without a language tag: widening only touches letters of ``lang``'s own alphabet.
    temporality = replace(lexicon.temporality,
                          historical=[_widen_bounded(rx, lang) for rx in lexicon.temporality.historical],
                          current=[_widen_bounded(rx, lang) for rx in lexicon.temporality.current])
    negation = replace(lexicon.negation, pseudo=[_widen_plain(rx, lang) for rx in lexicon.negation.pseudo])
    return replace(lexicon, matchers=matchers, modifiers=per_lang(lexicon.modifiers),
                   demographics=per_lang(lexicon.demographics), negation=negation, temporality=temporality,
                   temperature_context=[_widen_plain(rx, lang) for rx in lexicon.temperature_context])


# ------------------------------------------------------------------ vocabulary
_ALPHABET = {"hy": re.compile(r"[Ա-֏]"), "ru": re.compile(r"[Ѐ-ӿ]"), "en": re.compile(r"[a-z]")}
_NATIVE_WORD = re.compile(r"\w+", re.UNICODE)


def vocabulary(lexicon: Lexicon, lang: str) -> Dict[str, str]:
    """canonical spelling → native spelling, for whole words the lexicon knows in ``lang``.

    Sources: negation cues, connectives, temporal scope breakers, semantic stop-words and the
    per-concept exemplar phrases (all whole words, unlike the regex patterns).
    """
    def words() -> Iterable[str]:
        neg = lexicon.negation
        for seq in (*neg.pre, *neg.post):
            yield from seq
        yield from neg.terminators
        yield from lexicon.temporality.scope_breakers
        yield from lexicon.semantic_stopwords
        for per_lang in lexicon.exemplars.values():
            for phrase in per_lang.get(lang, []):
                yield from _NATIVE_WORD.findall(phrase.lower())

    out: Dict[str, str] = {}
    for w in words():
        w = w.lower()
        if _ALPHABET[lang].search(w) and not any(ch.isdigit() for ch in w):
            out.setdefault(canonical(w, lang), w)
    return out


# ------------------------------------------------------------------ spelling statistics
_LETTERS = re.compile(r"[^\W\d_]+", re.UNICODE)
MIN_LETTERS = 8          # shorter text ("ok", "barev") is too little evidence to leave the English default


def _lexicon_text(lexicon: Lexicon, lang: str) -> Iterable[str]:
    """Every piece of ``lang`` text the lexicon holds: pattern literals, exemplar phrases, cue words."""
    def literal(rx: Pattern[str]) -> str:
        return re.sub(r"\\.", " ", rx.pattern)          # drop escapes such as \w

    for m in lexicon.matchers:
        if m.lang == lang:
            regexes = [m.regex] if isinstance(m, PhraseMatcher) else [m.regex_a, m.regex_b]
            yield from (literal(rx) for rx in regexes)
    for cues in (lexicon.modifiers, lexicon.demographics):
        for items in cues.values():
            yield from (literal(rx) for lg, rx in items if lg == lang)
    for per_lang in lexicon.exemplars.values():
        yield from per_lang.get(lang, [])
    yield from vocabulary(lexicon, lang).values()


class SpellingModel:
    """Letter-pair statistics of one language, learned from the lexicon's own text.

    ``score`` is the mean log-probability per letter pair (add-one smoothing, word edges marked), so it
    says how typical a spelling is for the language: "похоже" scores well as Russian, "պոխոժե" poorly
    as Armenian.
    """

    def __init__(self, lexicon: Lexicon, lang: str):
        self.pairs: Counter = Counter()
        self.firsts: Counter = Counter()
        for chunk in _lexicon_text(lexicon, lang):
            for word in _LETTERS.findall(chunk.lower()):
                if _ALPHABET[lang].search(word):
                    for a, b in _pairs(word):
                        self.pairs[a, b] += 1
                        self.firsts[a] += 1
        self.alphabet = len(self.firsts) + 1                 # letters + end-of-word

    def score(self, text: str) -> Tuple[float, int]:
        """(mean log-probability per letter pair, number of pairs)."""
        total, n = 0.0, 0
        for word in _LETTERS.findall(text.lower()):
            for a, b in _pairs(word):
                total += math.log((self.pairs[a, b] + 1) / (self.firsts[a] + self.alphabet))
                n += 1
        return (total / n if n else float("-inf")), n


def _pairs(word: str) -> Iterable[Tuple[str, str]]:
    marked = f"^{word}$"
    return zip(marked, marked[1:], strict=False)


# ------------------------------------------------------------------ choosing a reading
@dataclass(frozen=True)
class Reading:
    lang: str                       # "en" | "hy" | "ru"
    text: str                       # the text in that language's own alphabet
    romanized: bool                 # True when the text was typed in Latin letters and transliterated
    confidence: float
    decided_by: str                 # "spelling" | "findings" | "default"
    # Per candidate: (findings recognised, or None if the reading was not eligible; spelling score).
    evidence: Dict[str, Tuple[Optional[int], float]]
    # For a romanized reading: for every character of ``text``, the range of the Latin input it came from.
    offsets: Offsets = field(default_factory=list)


class LatinReader:
    """Decides how to read Latin-script text: as English, romanized Armenian or romanized Russian.

    1. A romanized reading is eligible only if its spelling is more typical of its language than the
       original is of English. "Can I reschedule…" stays English even though "can" is ցան (a rash) in
       Armenian. Ordinary English text stops here, at the cost of three spelling scores.
    2. Among English and the eligible readings, the one in which the lexicon recognises the most
       findings wins (cheap lexicon-only extraction).
    3. On a tie (often 0-0-0 for non-clinical text, or a loanword such as "insult" that both Armenian
       and Russian use), the most typical spelling wins, except that text with fewer than
       ``MIN_LETTERS`` letters stays English: there is too little to go on. When nothing clinical was
       recognised at all, a romanized reading also needs one word the lexicon knows in its language,
       so keyboard mashing is not "detected" as Armenian or Russian.
    """

    def __init__(self, kb: KnowledgeBase, semantic=None, spelling: bool = True):
        self.lexicons = {"en": kb.lexicon, **{lg: widen_lexicon(kb.lexicon, lg) for lg in ROMANIZABLE}}
        self.vocab = {lg: vocabulary(kb.lexicon, lg) for lg in self.lexicons}
        self.spelling = {lg: SpellingModel(kb.lexicon, lg) for lg in self.lexicons}
        # Full extractors for romanized readings; the choice itself uses cheap lexicon-only probes.
        self.extractors = {lg: SymptomExtractor(replace(kb, lexicon=self.lexicons[lg]), semantic, spelling)
                           for lg in ROMANIZABLE}
        self._probes = {lg: SymptomExtractor(replace(kb, lexicon=lx), spelling=False)
                        for lg, lx in self.lexicons.items()}

    def native(self, text: str, lang: str) -> str:
        """Transliterate, then snap each word the lexicon knows to its native spelling."""
        return self.native_with_offsets(text, lang)[0]

    def native_with_offsets(self, text: str, lang: str) -> Tuple[str, Offsets]:
        """``native`` plus, for every output character, the range of ``text`` it came from.

        Each Latin word becomes one native word, so every letter of that word maps to the whole Latin word;
        everything else (spaces, digits, punctuation) is copied one for one.
        """
        vocab = self.vocab[lang]
        low = text.lower()
        out: List[str] = []
        offs: Offsets = []
        pos = 0
        for m in _LATIN_WORD.finditer(low):
            out.append(low[pos:m.start()])
            offs.extend((k, k + 1) for k in range(pos, m.start()))
            word = transliterate(m.group(0), lang)
            word = vocab.get(canonical(word, lang), word)
            out.append(word)
            offs.extend([(m.start(), m.end())] * len(word))
            pos = m.end()
        out.append(low[pos:])
        offs.extend((k, k + 1) for k in range(pos, len(low)))
        return "".join(out), offs

    def known_words(self, text: str, lang: str) -> int:
        """How many words of ``text`` the lexicon knows in ``lang`` (cue words, connectives, exemplar words)."""
        vocab = self.vocab[lang]
        return sum(canonical(w, lang) in vocab for w in _NATIVE_WORD.findall(text.lower()))

    def read(self, text: str) -> Reading:
        readings = {lg: self.native_with_offsets(text, lg) for lg in ROMANIZABLE}
        candidates = {"en": text, **{lg: native for lg, (native, _) in readings.items()}}
        spelling = {lg: self.spelling[lg].score(t) for lg, t in candidates.items()}
        eligible = ["en"] + [lg for lg in ROMANIZABLE if spelling[lg][0] > spelling["en"][0]]
        if len(eligible) == 1:
            return Reading("en", text, False, 1.0, "spelling", {lg: (None, round(spelling[lg][0], 3))
                                                                 for lg in candidates})

        found = {lg: _recognised(self._probes[lg].extract(candidates[lg])) for lg in eligible}
        evidence = {lg: (found.get(lg), round(spelling[lg][0], 3)) for lg in candidates}
        top = max(found.values())
        tied = [lg for lg in eligible if found[lg] == top]
        if top == 0:
            # Nothing clinical in any reading: a romanized one must at least contain a word the lexicon knows in
            # that language ("barev, uzum em grancvel" has եմ). Keyboard mashing ("asdkjh qweqwe") stays English.
            tied = [lg for lg in tied if lg == "en" or self.known_words(candidates[lg], lg)]
        if len(tied) == 1 and top > 0:
            best, by = tied[0], "findings"
            confidence = found[best] / sum(found.values())
        elif tied == ["en"] or ("en" in tied and sum(len(w) for w in _LETTERS.findall(text)) < MIN_LETTERS):
            best, by, confidence = "en", "default", 1.0
        else:
            best, by = max(tied, key=lambda lg: spelling[lg][0]), "spelling"
            # Posterior of the letter-pair models over the tied readings (equal priors).
            n = spelling[best][1]
            confidence = 1 / sum(math.exp(n * (spelling[lg][0] - spelling[best][0])) for lg in tied)
        return Reading(best, candidates[best], best != "en", round(confidence, 3), by, evidence,
                       readings[best][1] if best != "en" else [])


def _recognised(extraction: ExtractionResult) -> int:
    """Findings matched by the lexicon itself (present, negated or past), not by the fuzzy fallback."""
    return sum(f.source != "semantic" for f in (*extraction.findings, *extraction.negated, *extraction.historical))
