"""Trilingual NegEx-style negation detection."""
from __future__ import annotations

from dataclasses import dataclass
from typing import AbstractSet, Iterable, Optional, Sequence, Tuple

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
    def check(self, stream: TokenStream, first: int, last: int,
              gap: Iterable[int] = (), consumed: AbstractSet[int] = frozenset()) -> NegationResult:
        """Decide whether the finding covering tokens ``first..last`` is negated.

        ``consumed`` holds tokens inside another finding's phrase. A cue there belongs to that
        phrase («не» in «не чувствую ног», "not" in "not breathing") and negates nothing else.
        """
        for scan in (self._check_gap(stream, gap, consumed),
                     self._check_pre(stream, first, consumed),
                     self._check_post(stream, first, last, consumed)):
            if scan.negated:
                return scan
        return NOT_NEGATED

    def negated_nearby(self, stream: TokenStream, first: int, last: int, reach: int = 2) -> bool:
        """True if a negation cue sits right next to tokens ``first..last`` (at most ``reach`` words before)."""
        for idx in range(first - 1, max(-1, first - 1 - reach), -1):
            if stream[idx].is_punct:
                break
            if self._is_live_cue(stream, idx):
                return True
        return last + 1 < len(stream) and self._match_sequence(stream, last + 1, self.cfg.post) is not None

    def _is_live_cue(self, stream: TokenStream, idx: int, consumed: AbstractSet[int] = frozenset()) -> bool:
        tok = stream[idx].text
        if tok not in self._pre_single or idx in consumed:
            return False
        nxt = idx + 1
        if nxt < len(stream) and self.cfg.is_pseudo(stream[nxt].text):
            return False
        return True

    def _check_gap(self, stream: TokenStream, gap: Iterable[int],
                   consumed: AbstractSet[int] = frozenset()) -> NegationResult:
        for idx in gap:
            if self._is_live_cue(stream, idx, consumed):
                return NegationResult(True, stream[idx].text, "gap")
        return NOT_NEGATED

    def _check_pre(self, stream: TokenStream, first: int,
                   consumed: AbstractSet[int] = frozenset()) -> NegationResult:
        words = 0
        window = self.cfg.pre_window
        in_list: Optional[bool] = None
        idx = first - 1
        while idx >= 0 and words <= window:
            tok = stream[idx]
            if tok.text in ",()":
                # "does not have fever, chills, nausea or vomiting": a comma list that ends with
                # a disjunction stays inside the negation that opens it.
                if in_list is None:
                    in_list = self._list_ends_with_disjunction(stream, idx)
                if in_list:
                    window = max(window, self.cfg.list_pre_window)
                    idx -= 1
                    continue
                break
            if tok.is_punct or tok.text in self.cfg.terminators:
                break
            if self._is_live_cue(stream, idx, consumed) and not (tok.text in self.cfg.short_scope and words > 0):
                return NegationResult(True, tok.text, "list" if in_list else "pre")
            words += 1
            idx -= 1
        return NOT_NEGATED

    def _list_ends_with_disjunction(self, stream: TokenStream, comma: int) -> bool:
        """True if the list that continues after ``comma`` reaches a disjunction before the sentence ends."""
        for k in range(comma + 1, len(stream)):
            text = stream[k].text
            if text in self.cfg.disjunctions:
                return True
            if text in ".!?;:" or (text in self.cfg.terminators and text not in self.cfg.list_coordinators):
                return False
        return False

    def _check_post(self, stream: TokenStream, first: int, last: int,
                    consumed: AbstractSet[int] = frozenset()) -> NegationResult:
        idx, counted = last + 1, 0
        budget = self.cfg.post_window
        in_list = False
        while idx < len(stream) and counted < budget:
            tok = stream[idx]
            if tok.is_punct:
                after = self._skip_relative_clause(stream, idx)
                if after is None:
                    break
                idx = after
                continue
            if tok.text in self.cfg.fillers:
                idx += 1
                continue
            if not in_list and tok.text in self.cfg.list_coordinators and self._may_extend(stream, first, tok.text):
                # "abdominal pain or fever: none" — keep looking for a cue that ends the clause.
                in_list, budget = True, counted + 1 + self.cfg.list_window
                idx += 1
                counted += 1
                continue
            if tok.text in self.cfg.terminators:
                break
            seq = None if idx in consumed else self._match_sequence(stream, idx, self.cfg.post)
            if seq:
                nxt = idx + len(seq)
                if nxt < len(stream) and self.cfg.is_pseudo(stream[nxt].text):
                    idx += 1
                    counted += 1
                    continue
                if in_list and not self._ends_clause(stream, nxt):
                    break
                return NegationResult(True, " ".join(seq), "list" if in_list else "post")
            idx += 1
            counted += 1
        return NOT_NEGATED

    def _skip_relative_clause(self, stream: TokenStream, comma: int, longest: int = 12) -> Optional[int]:
        """Index after ", который … ," when ``comma`` opens a relative clause, else None."""
        if stream[comma].text != "," or comma + 1 >= len(stream) \
                or stream[comma + 1].text not in self.cfg.relative_pronouns:
            return None
        for k in range(comma + 2, min(len(stream), comma + 2 + longest)):
            if stream[k].text in ".!?;:":
                return None
            if stream[k].text == ",":
                return k + 1
        return None

    def _may_extend(self, stream: TokenStream, first: int, coordinator: str) -> bool:
        """A list may be negated by a cue after it, except across a Russian «и» after a nominative noun."""
        if coordinator in self.cfg.conjunctions_need_case:
            return stream[first].text not in self.cfg.nominative_blockers
        return True

    def _ends_clause(self, stream: TokenStream, idx: int) -> bool:
        while idx < len(stream) and stream[idx].text in self.cfg.fillers:
            idx += 1
        return idx >= len(stream) or stream[idx].is_punct

    @staticmethod
    def _match_sequence(stream: TokenStream, idx: int,
                        sequences: Sequence[Tuple[str, ...]]) -> Optional[Tuple[str, ...]]:
        for seq in sequences:  # longest first
            end = idx + len(seq)
            if end <= len(stream) and all(stream[idx + k].text == seq[k] for k in range(len(seq))):
                return seq
        return None
