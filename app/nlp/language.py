"""Script-based language identification for Armenian / Russian / English.

The three target languages use three distinct alphabets (Armenian, Cyrillic,
Latin), so character-script statistics are a fast, dependency-free and
highly accurate identifier.  Code-switching (very common in Armenia, e.g.
Armenian sentences with Russian medical terms) is reported via ``is_mixed``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict

MIXED_THRESHOLD = 0.2


@dataclass(frozen=True)
class LanguageResult:
    primary: str                       # "hy" | "ru" | "en" | "unknown"
    confidence: float
    is_mixed: bool
    distribution: Dict[str, float] = field(default_factory=dict)


def _script_of(ch: str) -> str:
    cp = ord(ch)
    if 0x0531 <= cp <= 0x058F or 0xFB13 <= cp <= 0xFB17:
        return "hy"
    if 0x0400 <= cp <= 0x04FF:
        return "ru"
    if ("a" <= ch <= "z") or ("A" <= ch <= "Z"):
        return "en"
    return ""


def detect_language(text: str, hint: str = None) -> LanguageResult:
    counts = {"hy": 0, "ru": 0, "en": 0}
    for ch in text:
        script = _script_of(ch)
        if script:
            counts[script] += 1
    total = sum(counts.values())
    if total == 0:
        lang = hint if hint in counts else "unknown"
        return LanguageResult(lang, 0.0, False, {k: 0.0 for k in counts})

    dist = {k: round(v / total, 3) for k, v in counts.items()}
    ranked = sorted(dist.items(), key=lambda kv: kv[1], reverse=True)
    primary, share = ranked[0]
    is_mixed = ranked[1][1] >= MIXED_THRESHOLD
    return LanguageResult(primary, share, is_mixed, dist)
