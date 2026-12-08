"""Semantic fallback matcher."""
from __future__ import annotations

import logging
import math
import os
import shutil
from collections import Counter
from typing import Dict, FrozenSet, Iterable, List, Optional, Sequence, Set, Tuple

from app.nlp.extractor import Mention
from app.nlp.tokenizer import Token, TokenStream

log = logging.getLogger(__name__)

MAX_WINDOW = 4
MIN_TOKEN_CHARS = 4
TOKEN_ALIGN_MIN = 0.4
# Similarity thresholds chosen by scripts/tune.py on development data only (docs/tuning.md);
# tests/test_tuning.py fails if they drift from the tuned values.
DEFAULT_THRESHOLDS = {"charngram": 0.62, "transformer": 0.96}


class CharNgramBackend:
    name = "charngram"

    def __init__(self, labels: Sequence[str], phrases: Sequence[str], n: int = 3,
                 stopwords: FrozenSet[str] = frozenset()):
        self.n = n
        self.stopwords = stopwords
        self.labels = list(labels)
        self.phrases = list(phrases)
        self.lengths = [len(p) for p in phrases]
        grams = [self._grams(p) for p in phrases]
        df = Counter(g for gs in grams for g in set(gs))
        total = len(phrases)
        self.idf = {g: math.log((1 + total) / (1 + c)) + 1.0 for g, c in df.items()}
        self.vectors = [self._vector(g) for g in grams]

    def _grams(self, text: str) -> List[str]:
        out: List[str] = []
        for word in text.split():
            padded = f"#{word}#"
            out.extend(padded[i:i + self.n] for i in range(max(1, len(padded) - self.n + 1)))
        return out

    def _vector(self, grams: Iterable[str]) -> Dict[str, float]:
        tf = Counter(grams)
        vec = {g: c * self.idf.get(g, 1.0) for g, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {g: v / norm for g, v in vec.items()}

    def best(self, phrases: Sequence[str]) -> List[Tuple[str, float, str]]:
        results = []
        for phrase in phrases:
            q = self._vector(self._grams(phrase))
            best_label, best_score, best_exemplar = "", 0.0, ""
            for label, vec, length, exemplar in zip(self.labels, self.vectors, self.lengths, self.phrases, strict=True):
                score = sum(w * vec.get(g, 0.0) for g, w in q.items())
                if score <= best_score:
                    continue
                # Penalise length mismatch ("хочу" vs "хочу умереть").
                score *= math.sqrt(min(len(phrase), length) / max(len(phrase), length))
                if score > best_score and self._aligned(phrase, exemplar):
                    best_label, best_score, best_exemplar = label, score, exemplar
            results.append((best_label, best_score, best_exemplar))
        return results

    def _aligned(self, window: str, exemplar: str) -> bool:
        """Token alignment guard."""
        w_toks = [t for t in window.split() if len(t) >= 3 and t not in self.stopwords]
        e_toks = [t for t in exemplar.split() if len(t) >= 3 and t not in self.stopwords]
        if not w_toks or not e_toks:
            return False

        def sim(a: str, b: str) -> float:
            ga, gb = set(self._grams(a)), set(self._grams(b))
            return 2 * len(ga & gb) / (len(ga) + len(gb))

        if not all(max(sim(w, e) for e in e_toks) >= TOKEN_ALIGN_MIN for w in w_toks):
            return False
        return all(max(sim(e, w) for w in w_toks) >= TOKEN_ALIGN_MIN for e in e_toks)


class TransformerBackend:  # pragma: no cover - optional dependency (requirements-ml.txt)
    """HuggingFace sentence encoder: multilingual MiniLM, int8-quantised ONNX export, run with ONNX Runtime.

    The model is the official ``sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`` (118 M
    parameters, 50+ languages including Armenian and Russian), pinned to one revision. Its int8 ONNX file
    is 118 MB and needs no PyTorch. Sentence embedding = mean of the token embeddings over the attention
    mask, L2-normalised, exactly as sentence-transformers computes it.
    """
    name = "transformer"
    REPO = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
    FILES = {"model": "onnx/model_quint8_avx2.onnx", "tokenizer": "tokenizer.json"}
    MAX_TOKENS = 128

    def __init__(self, labels: Sequence[str], phrases: Sequence[str], model_dir: Optional[str] = None):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self._np = np
        paths = self.locate(model_dir)
        self.tokenizer = Tokenizer.from_file(paths["tokenizer"])
        self.tokenizer.enable_truncation(self.MAX_TOKENS)
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")  # noqa: S106 - XLM-R padding token
        options = ort.SessionOptions()
        options.log_severity_level = 3
        self.session = ort.InferenceSession(paths["model"], options, providers=["CPUExecutionProvider"])
        self._inputs = {i.name for i in self.session.get_inputs()}
        self.labels = list(labels)
        self.phrases = list(phrases)
        self.matrix = self.encode(self.phrases)

    @classmethod
    def locate(cls, model_dir: Optional[str] = None) -> Dict[str, str]:
        """Model files from ``model_dir`` (offline, e.g. baked into the Docker image) or the HF Hub cache."""
        if model_dir:
            return {k: os.path.join(model_dir, os.path.basename(v)) for k, v in cls.FILES.items()}
        from huggingface_hub import hf_hub_download
        return {k: hf_hub_download(cls.REPO, v, revision=cls.REVISION) for k, v in cls.FILES.items()}

    @classmethod
    def download(cls, target: str) -> None:
        """Copy the pinned model files into ``target`` (used by the Docker build)."""
        os.makedirs(target, exist_ok=True)
        for src in cls.locate().values():
            shutil.copy(src, os.path.join(target, os.path.basename(src)))

    def encode(self, texts: Sequence[str]):
        np = self._np
        encoded = self.tokenizer.encode_batch(list(texts))
        ids = np.array([e.ids for e in encoded], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
        feeds = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self._inputs:
            feeds["token_type_ids"] = np.zeros_like(ids)
        tokens = self.session.run(None, feeds)[0]
        weights = mask[..., None].astype(np.float32)
        pooled = (tokens * weights).sum(axis=1) / np.clip(weights.sum(axis=1), 1e-9, None)
        return pooled / np.linalg.norm(pooled, axis=1, keepdims=True)

    def best(self, phrases: Sequence[str]) -> List[Tuple[str, float, str]]:
        if not phrases:
            return []
        sims = self.encode(phrases) @ self.matrix.T
        out = []
        for row in sims:
            idx = int(row.argmax())
            out.append((self.labels[idx], float(row[idx]), self.phrases[idx]))
        return out


class SemanticMatcher:
    """Applies a backend over uncovered token windows and emits mentions."""

    def __init__(self, exemplars: Dict[str, Dict[str, List[str]]], backend: str = "charngram",
                 threshold: Optional[float] = None, stopwords: Iterable[str] = (),
                 negation_cues: Iterable[str] = (), model_dir: Optional[str] = None):
        self.stopwords = frozenset(stopwords)
        self.negation_cues = frozenset(negation_cues)
        labels, phrases = [], []
        for key, per_lang in exemplars.items():
            for lang_phrases in per_lang.values():
                for p in lang_phrases:
                    labels.append(key)
                    phrases.append(p.lower())
        self.backend = self._make_backend(backend, labels, phrases, self.stopwords, model_dir)
        default = DEFAULT_THRESHOLDS[self.backend.name]
        self.threshold = threshold if threshold is not None else default

    @staticmethod
    def _make_backend(name: str, labels, phrases, stopwords, model_dir: Optional[str] = None):
        if name == "transformer":
            try:
                return TransformerBackend(labels, phrases, model_dir)
            except Exception as exc:  # pragma: no cover
                log.warning("Transformer backend unavailable (%s); using char n-grams", exc)
        return CharNgramBackend(labels, phrases, stopwords=stopwords)

    def _negated(self, phrase: str) -> bool:
        return any(tok in self.negation_cues for tok in phrase.split())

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
                    if win[-1].index - win[0].index != size - 1:
                        break
                    if not any(len(t.text) >= MIN_TOKEN_CHARS and t.text.isalpha()
                               and t.text not in self.stopwords for t in win):
                        continue
                    candidates.append((win[0], win[-1], " ".join(t.text for t in win)))
        if not candidates:
            return []

        scored = [
            (score, label, first, last, phrase)
            for (first, last, phrase), (label, score, exemplar) in zip(
                candidates, self.backend.best([c[2] for c in candidates]), strict=True)
            if score >= self.threshold and self._negated(phrase) == self._negated(exemplar)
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
