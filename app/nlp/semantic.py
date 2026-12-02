"""Semantic fallback matcher.

The lexicon is precise but brittle against typos ("hedache", "темпиратура")
and paraphrases.  For text regions *not* already covered by a lexicon match,
we slide token windows (1–4 tokens) over each clause and compare them with
the concept exemplars from the lexicon.

Two interchangeable backends:

* :class:`CharNgramBackend` (default) – character tri-gram TF-IDF cosine.
  Pure Python, deterministic, no model download; robust to misspellings
  and inflection in all three scripts.
* :class:`TransformerBackend` – multilingual sentence embeddings from
  HuggingFace (``paraphrase-multilingual-MiniLM-L12-v2``, 118 M params,
  covers hy/ru/en).  Enabled with ``TRIAGE_SEMANTIC_BACKEND=transformer``
  when ``sentence-transformers`` is installed; falls back gracefully.

Semantic matches carry their similarity as confidence and are flagged for
human review if they drive a high-acuity decision.
"""
from __future__ import annotations

import logging
import math
from collections import Counter
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from app.nlp.extractor import Mention
from app.nlp.tokenizer import Token, TokenStream

log = logging.getLogger(__name__)

MAX_WINDOW = 4
MIN_TOKEN_CHARS = 4
TOKEN_ALIGN_MIN = 0.4


class CharNgramBackend:
    name = "charngram"

    def __init__(self, labels: Sequence[str], phrases: Sequence[str], n: int = 3):
        self.n = n
        self.labels = list(labels)
        self.phrases = list(phrases)
        self.lengths = [len(p) for p in phrases]
        grams = [self._grams(p) for p in phrases]
        df = Counter(g for gs in grams for g in set(gs))
        total = len(phrases)
        self.idf = {g: math.log((1 + total) / (1 + c)) + 1.0 for g, c in df.items()}
        self.vectors = [self._vector(g) for g in grams]

    def _grams(self, text: str) -> List[str]:
        out = []
        for word in text.split():
            padded = f"#{word}#"
            out.extend(padded[i:i + self.n] for i in range(max(1, len(padded) - self.n + 1)))
        return out

    def _vector(self, grams: Iterable[str]) -> Dict[str, float]:
        tf = Counter(grams)
        vec = {g: c * self.idf.get(g, 1.0) for g, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {g: v / norm for g, v in vec.items()}

    def best(self, phrases: Sequence[str]) -> List[Tuple[str, float]]:
        results = []
        for phrase in phrases:
            q = self._vector(self._grams(phrase))
            best_label, best_score = "", 0.0
            for label, vec, length, exemplar in zip(self.labels, self.vectors, self.lengths, self.phrases):
                score = sum(w * vec.get(g, 0.0) for g, w in q.items())
                if score <= best_score:
                    continue
                # Length-ratio penalty: a fragment ("хочу") must not match a
                # longer exemplar ("хочу умереть") just because it is a prefix.
                score *= math.sqrt(min(len(phrase), length) / max(len(phrase), length))
                if score > best_score and self._aligned(phrase, exemplar):
                    best_label, best_score = label, score
            results.append((best_label, best_score))
        return results

    def _aligned(self, window: str, exemplar: str) -> bool:
        """Token alignment guard.

        Every content token of the window must fuzzily match some exemplar
        token and vice versa (bidirectional coverage).  Rejects "хочу продлить" ≈ "хочу умереть" (shared function
        word only) while accepting "shortnes of breth" ≈ "shortness of breath".
        """
        w_toks = [t for t in window.split() if len(t) >= 3]
        e_toks = [t for t in exemplar.split() if len(t) >= 3]
        if not w_toks or not e_toks:
            return False

        def sim(a: str, b: str) -> float:
            ga, gb = set(self._grams(a)), set(self._grams(b))
            return 2 * len(ga & gb) / (len(ga) + len(gb))

        if not all(max(sim(w, e) for e in e_toks) >= TOKEN_ALIGN_MIN for w in w_toks):
            return False
        return all(max(sim(e, w) for w in w_toks) >= TOKEN_ALIGN_MIN for e in e_toks)


class TransformerBackend:  # pragma: no cover - optional heavy dependency
    name = "transformer"

    def __init__(self, labels: Sequence[str], phrases: Sequence[str],
                 model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"):
        from sentence_transformers import SentenceTransformer  # lazy import

        self.labels = list(labels)
        self.model = SentenceTransformer(model_name)
        self.matrix = self.model.encode(list(phrases), normalize_embeddings=True)

    def best(self, phrases: Sequence[str]) -> List[Tuple[str, float]]:
        if not phrases:
            return []
        emb = self.model.encode(list(phrases), normalize_embeddings=True)
        sims = emb @ self.matrix.T
        out = []
        for row in sims:
            idx = int(row.argmax())
            out.append((self.labels[idx], float(row[idx])))
        return out


class SemanticMatcher:
    """Applies a backend over uncovered token windows and emits mentions."""

    def __init__(self, exemplars: Dict[str, Dict[str, List[str]]], backend: str = "charngram",
                 threshold: Optional[float] = None):
        labels, phrases = [], []
        for key, per_lang in exemplars.items():
            for lang_phrases in per_lang.values():
                for p in lang_phrases:
                    labels.append(key)
                    phrases.append(p.lower())
        self.backend = self._make_backend(backend, labels, phrases)
        default = 0.80 if self.backend.name == "transformer" else 0.60
        self.threshold = threshold if threshold is not None else default

    @staticmethod
    def _make_backend(name: str, labels, phrases):
        if name == "transformer":
            try:
                return TransformerBackend(labels, phrases)
            except Exception as exc:  # pragma: no cover
                log.warning("Transformer backend unavailable (%s); using char n-grams", exc)
        return CharNgramBackend(labels, phrases)

    @property
    def backend_name(self) -> str:
        return self.backend.name

    def match(self, stream: TokenStream, covered: Set[int]) -> List[Mention]:
        candidates: List[Tuple[Token, Token, str]] = []
        for clause in stream.clauses():
            words = [t for t in clause if t.index not in covered]
            for i in range(len(words)):
                for size in range(1, MAX_WINDOW + 1):
                    win = words[i:i + size]
                    if len(win) < size:
                        break
                    # windows must be contiguous in the original text
                    if win[-1].index - win[0].index != size - 1:
                        break
                    if not any(len(t.text) >= MIN_TOKEN_CHARS and t.text.isalpha() for t in win):
                        continue
                    candidates.append((win[0], win[-1], " ".join(t.text for t in win)))
        if not candidates:
            return []

        scored = [
            (score, label, first, last, phrase)
            for (first, last, phrase), (label, score) in zip(
                candidates, self.backend.best([c[2] for c in candidates]))
            if score >= self.threshold
        ]
        scored.sort(key=lambda x: x[0], reverse=True)
        taken: Set[int] = set()
        out: List[Mention] = []
        for score, label, first, last, phrase in scored:
            span = set(range(first.index, last.index + 1))
            if span & taken:
                continue
            taken |= span
            out.append(Mention(label, first.start, last.end, first.index, last.index,
                               f"semantic:{self.backend.name}", "", "semantic",
                               round(min(score, 0.99), 3), text=phrase))
        return out
