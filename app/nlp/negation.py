"""Trilingual NegEx-style negation detection.

Three scopes are checked for every candidate finding:

1. **pre**  – a cue up to ``pre_window`` tokens *before* the finding
   ("no fever", "нет температуры", "առանց ջերմության");
2. **gap**  – a cue *between* the two components of a proximity match
   ("голова не болит", "կուրծքս չի ցավում", "my head doesn't hurt");
3. **post** – a cue right *after* the finding — essential for SOV Armenian
   and for Russian existential negation ("ջերմություն չունեմ",
   "температуры нет").

Scopes never cross punctuation or terminators ("but", "но", "բայց", "and" …).
Pseudo-negations ("doesn't go away", "не проходит", "չի անցնում",
"не могу …") are recognised and ignored: they express persistence or
inability, not absence.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional, Sequence, Tuple

from app.knowledge.lexicon import NegationConfig
from app.nlp.tokenizer import TokenStream


@dataclass(frozen=True)
class NegationResult:
    negated: bool
    cue: Optional[str] = None
    scope: Optional[str] = None  # "pre" | "gap" | "post"


NOT_NEGATED = NegationResult(False)


class NegationDetector:
    def __init__(self, config: NegationConfig):
        self.cfg = config
        self._pre_single = frozenset(seq[0] for seq in config.pre if len(seq) == 1)

    # ------------------------------------------------------------------
    def check(self, stream: TokenStream, first: int, last: int,
              gap: Iterable[int] = ()) -> NegationResult:
        """Decide whether the finding covering tokens ``first..last`` is negated."""
        for scan in (self._check_gap(stream, gap),
                     self._check_pre(stream, first),
                     self._check_post(stream, last)):
            if scan.negated:
                return scan
        return NOT_NEGATED

    def _is_live_cue(self, stream: TokenStream, idx: int) -> bool:
        tok = stream[idx].text
        if tok not in self._pre_single:
            return False
        nxt = idx + 1
        if nxt < len(stream) and self.cfg.is_pseudo(stream[nxt].text):
            return False
        return True

    def _check_gap(self, stream: TokenStream, gap: Iterable[int]) -> NegationResult:
        for idx in gap:
            if self._is_live_cue(stream, idx):
                return NegationResult(True, stream[idx].text, "gap")
        return NOT_NEGATED

    def _check_pre(self, stream: TokenStream, first: int) -> NegationResult:
        words = 0
        idx = first - 1
        while idx >= 0 and words <= self.cfg.pre_window:
            tok = stream[idx]
            if tok.is_punct or tok.text in self.cfg.terminators:
                break
            if self._is_live_cue(stream, idx):
                return NegationResult(True, tok.text, "pre")
            words += 1
            idx -= 1
        return NOT_NEGATED

    def _check_post(self, stream: TokenStream, last: int) -> NegationResult:
        start = last + 1
        for offset in range(self.cfg.post_window):
            idx = start + offset
            if idx >= len(stream):
                break
            tok = stream[idx]
            if tok.is_punct or tok.text in self.cfg.terminators:
                break
            seq = self._match_sequence(stream, idx, self.cfg.post)
            if seq:
                nxt = idx + len(seq)
                if nxt < len(stream) and self.cfg.is_pseudo(stream[nxt].text):
                    continue
                return NegationResult(True, " ".join(seq), "post")
        return NOT_NEGATED

    @staticmethod
    def _match_sequence(stream: TokenStream, idx: int,
                        sequences: Sequence[Tuple[str, ...]]) -> Optional[Tuple[str, ...]]:
        for seq in sequences:  # longest first
            end = idx + len(seq)
            if end <= len(stream) and all(stream[idx + k].text == seq[k] for k in range(len(seq))):
                return seq
        return None
