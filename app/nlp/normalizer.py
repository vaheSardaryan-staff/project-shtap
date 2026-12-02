"""Unicode / orthographic normalisation for Armenian, Russian and English."""
from __future__ import annotations

import re
import unicodedata
from typing import List, Tuple

# For every character of a processed text, the [start, end) range of the source text it came from.
Offsets = List[Tuple[int, int]]

# Armenian marks written inside words ("ցավո՞ւմ").
_ARMENIAN_INWORD_MARKS = dict.fromkeys(map(ord, "՛՜՞՟"), None)
_TRANSLATE = {
    ord("։"): ".",
    ord("՝"): ",",
    ord("’"): "'", ord("‘"): "'", ord("ʼ"): "'", ord("`"): "'",
    ord("–"): "-", ord("—"): "-",
    ord("«"): '"', ord("»"): '"', ord("“"): '"', ord("”"): '"',
    ord("ё"): "е",
    ord(" "): " ",
}
_COMBINING_ACUTE = "́"  # Russian stress marks (боли́т)
_WHITESPACE = re.compile(r"\s+")
_ARM_COLON_STOP = re.compile(r"(?<=[ա-և]):(?=\s|$)")


def normalize(text: str) -> str:
    """Return canonical text used by every downstream NLP stage."""
    if not text:
        return ""
    out = unicodedata.normalize("NFC", text)
    out = out.replace(_COMBINING_ACUTE, "")
    out = out.lower()
    out = out.translate(_ARMENIAN_INWORD_MARKS).translate(_TRANSLATE)
    out = _ARM_COLON_STOP.sub(".", out)
    out = _WHITESPACE.sub(" ", out).strip()
    return out


def normalize_with_offsets(text: str) -> Tuple[str, str, Offsets]:
    """``normalize`` that also records where every output character came from.

    Returns ``(source, normalized, offsets)``. ``source`` is ``text`` in Unicode NFC, which is what the
    patient sees highlighted. ``offsets[j]`` is the range of ``source`` that ``normalized[j]`` came from,
    so a finding's span in the normalised text can be shown on the patient's own words. ``normalized``
    equals ``normalize(text)`` (a test checks this on every corpus sentence).
    """
    source = unicodedata.normalize("NFC", text or "")
    chars: List[str] = []
    offs: Offsets = []
    for i, ch in enumerate(source):
        if ch == _COMBINING_ACUTE:
            continue
        for c in ch.lower().translate(_ARMENIAN_INWORD_MARKS).translate(_TRANSLATE):
            chars.append(c)
            offs.append((i, i + 1))
    joined = _ARM_COLON_STOP.sub(".", "".join(chars))          # one character for one: offsets unchanged
    out: List[str] = []
    out_offs: Offsets = []
    for c, o in zip(joined, offs, strict=True):
        if c.isspace():
            if not out or out[-1] == " ":                       # leading or repeated whitespace
                continue
            c = " "
        out.append(c)
        out_offs.append(o)
    if out and out[-1] == " ":
        out.pop()
        out_offs.pop()
    return source, "".join(out), out_offs
