"""Unicode / orthographic normalisation for Armenian, Russian and English."""
from __future__ import annotations

import re
import unicodedata

# Armenian punctuation:  ՛ (emphasis) ՜ (exclamation) ՞ (question) are written
# *inside* words ("ցավո՞ւմ") and must be removed so stems still match.
_ARMENIAN_INWORD_MARKS = dict.fromkeys(map(ord, "՛՜՞՟"), None)
_TRANSLATE = {
    ord("։"): ".",   # Armenian full stop  ։
    ord("՝"): ",",   # Armenian comma      ՝
    ord("’"): "'", ord("‘"): "'", ord("ʼ"): "'", ord("`"): "'",
    ord("–"): "-", ord("—"): "-",
    ord("«"): '"', ord("»"): '"', ord("“"): '"', ord("”"): '"',
    ord("ё"): "е",
    ord(" "): " ",
}
_COMBINING_ACUTE = "́"  # Russian stress marks (боли́т)
_WHITESPACE = re.compile(r"\s+")
# Armenian writers often use ASCII ":" as the full stop.
_ARM_COLON_STOP = re.compile(r"(?<=[ա-և]):(?=\s|$)")


def normalize(text: str) -> str:
    """Return canonical text used by every downstream NLP stage.

    NFC composition → case folding → script-specific punctuation repair →
    whitespace collapsing.  Character offsets reported by the extractor refer
    to this normalised string.
    """
    if not text:
        return ""
    out = unicodedata.normalize("NFC", text)
    out = out.replace(_COMBINING_ACUTE, "")
    out = out.lower()  # str.lower handles Armenian & Cyrillic correctly
    out = out.translate(_ARMENIAN_INWORD_MARKS).translate(_TRANSLATE)
    out = _ARM_COLON_STOP.sub(".", out)
    out = _WHITESPACE.sub(" ", out).strip()
    return out
