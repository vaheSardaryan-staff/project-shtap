"""Unicode / orthographic normalisation for Armenian, Russian and English."""
from __future__ import annotations

import re
import unicodedata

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
