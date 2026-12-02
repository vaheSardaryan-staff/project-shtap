"""Offset-preserving tokenizer with clause boundaries."""
from __future__ import annotations

import bisect
import re
from dataclasses import dataclass
from typing import List

_TOKEN_RE = re.compile(r"\d+(?:[.,]\d+)?|\w+(?:['-]\w+)*|[.,;:!?()]", re.UNICODE)
_PUNCT = frozenset(".,;:!?()")


@dataclass(frozen=True)
class Token:
    text: str
    start: int
    end: int
    index: int

    @property
    def is_punct(self) -> bool:
        return self.text in _PUNCT


class TokenStream:
    """Token list with fast character-offset → token-index lookup."""

    def __init__(self, text: str):
        self.text = text
        self.tokens: List[Token] = [
            Token(m.group(), m.start(), m.end(), i) for i, m in enumerate(_TOKEN_RE.finditer(text))
        ]
        self._starts = [t.start for t in self.tokens]
        self._ends = [t.end for t in self.tokens]

    def __len__(self) -> int:
        return len(self.tokens)

    def __getitem__(self, i: int) -> Token:
        return self.tokens[i]

    def first_token_at(self, char_start: int) -> int:
        """Index of the first token that ends after ``char_start``."""
        return bisect.bisect_right(self._ends, char_start)

    def last_token_before(self, char_end: int) -> int:
        """Index of the last token that starts before ``char_end``."""
        return bisect.bisect_left(self._starts, char_end) - 1

    def token_span(self, char_start: int, char_end: int):
        return self.first_token_at(char_start), self.last_token_before(char_end)

    def has_boundary_between(self, i: int, j: int) -> bool:
        """True if a punctuation token lies strictly between tokens i and j."""
        lo, hi = (i, j) if i < j else (j, i)
        return any(self.tokens[k].is_punct for k in range(lo + 1, hi))

    def has_sentence_boundary_between(self, i: int, j: int) -> bool:
        """True if a sentence-final mark (. ! ? ;) lies strictly between tokens i and j."""
        lo, hi = (i, j) if i < j else (j, i)
        return any(self.tokens[k].text in ".!?;" for k in range(lo + 1, hi))

    def clauses(self) -> List[List[Token]]:
        """Split into clauses on punctuation."""
        out: List[List[Token]] = []
        current: List[Token] = []
        for tok in self.tokens:
            if tok.is_punct:
                if current:
                    out.append(current)
                current = []
            else:
                current.append(tok)
        if current:
            out.append(current)
        return out
