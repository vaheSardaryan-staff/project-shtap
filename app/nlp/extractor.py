"""Regex-semantic symptom extractor."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

from app.knowledge import KnowledgeBase
from app.knowledge.lexicon import PhraseMatcher, ProximityMatcher
from app.knowledge.ontology import Concept
from app.nlp.negation import NOT_NEGATED, NegationDetector, NegationResult
from app.nlp.spelling import SpellingCorrector, dictionary_words
from app.nlp.tokenizer import TokenStream


@dataclass
class Mention:
    concept_key: str
    start: int
    end: int
    first_tok: int
    last_tok: int
    matcher: str
    lang: str
    kind: str                       # phrase | near | semantic | vital
    confidence: float
    gap: Tuple[int, ...] = ()
    negation: NegationResult = NOT_NEGATED
    text: str = ""
    historical: Optional[str] = None    # past-time cue that scopes this mention


@dataclass
class Finding:
    concept: Concept
    mentions: List[Mention]
    negated: bool
    modifiers: Set[str] = field(default_factory=set)
    historical: bool = False

    @property
    def historical_cue(self) -> Optional[str]:
        return next((m.historical for m in self.mentions if m.historical), None)

    @property
    def key(self) -> str:
        return self.concept.key

    @property
    def primary(self) -> Mention:
        pool = [m for m in self.mentions if m.negation.negated == self.negated] or self.mentions
        return max(pool, key=lambda m: (m.confidence, m.end - m.start))

    @property
    def source(self) -> str:
        kinds = {m.kind for m in self.mentions}
        if kinds & {"phrase", "near"}:
            return "lexicon"
        return "vital" if "vital" in kinds else "semantic"

    @property
    def confidence(self) -> float:
        return max(m.confidence for m in self.mentions)


@dataclass
class InferredDemographics:
    age_years: Optional[float] = None
    pregnant: Optional[bool] = None
    postpartum: Optional[bool] = None
    evidence: Dict[str, str] = field(default_factory=dict)


@dataclass
class Vitals:
    temperature_c: Optional[float] = None
    evidence: Optional[str] = None


@dataclass
class ExtractionResult:
    findings: List[Finding]
    negated: List[Finding]
    historical: List[Finding]
    vitals: Vitals
    demographics: InferredDemographics
    tokens: TokenStream


_TEMP_RE = re.compile(
    r"(?<![\d.,])(\d{2,3}(?:[.,]\d{1,2})?)\s*(°\s*[cfсф]?|градус\w*|աստիճան\w*)?(?![\d])"
)
_PREGNANCY_POST_NEG = frozenset({"չեմ", "չէ", "չի", "չէր", "չես", "нет"})


class SymptomExtractor:
    def __init__(self, kb: KnowledgeBase, semantic_matcher=None, spelling: bool = True):
        self.kb = kb
        self.lex = kb.lexicon
        self.negation = NegationDetector(kb.lexicon.negation)
        self.semantic = semantic_matcher
        # Every pattern the extractor reads, besides the concept matchers: the typo layer corrects towards
        # these words too ("Seevre" → "severe", «Темпреатура» → «Температура»).
        t = self.lex.temporality
        self._context_patterns: List[re.Pattern] = [
            *(r for cues in self.lex.modifiers.values() for _, r in cues),
            *(r for pats in self.lex.demographics.values() for _, r in pats),
            *t.historical, *t.current, *t.recurrence, *t.family_history, *t.relative_history, *t.event_anchors,
        ]
        self.spelling = None
        if spelling:
            protected = ({w for seq in (*self.lex.negation.pre, *self.lex.negation.post) for w in seq}
                         | set(self.lex.negation.terminators) | set(self.lex.semantic_stopwords)
                         | dictionary_words())
            extra = [r.pattern for r in (*self._context_patterns, *self.lex.temperature_context)]
            self.spelling = SpellingCorrector(self.lex, protected, extra)
    def extract(self, text: str) -> ExtractionResult:
        original, original_stream = text, TokenStream(text)
        fixes = self._typo_fixes(text, original_stream) if self.spelling is not None else {}
        if fixes:
            # The whole pipeline reads the corrected text; spans are mapped back to the patient's words below.
            text = self._apply(text, original_stream, fixes)
        stream = TokenStream(text)
        mentions = self._lexicon_mentions(text, stream)
        mentions = self._suppress_contained(mentions)
        # Lexicon 2.5: a negation word inside one finding's phrase («не чувствую ног») does not
        # negate a neighbouring finding («после падения»).
        phrase_tokens = [set(range(m.first_tok, m.last_tok + 1)) for m in mentions if m.kind == "phrase"]
        for m in mentions:
            own = set(range(m.first_tok, m.last_tok + 1))
            consumed = frozenset().union(*(t for t in phrase_tokens if not t <= own))
            m.negation = self.negation.check(stream, m.first_tok, m.last_tok, m.gap, consumed)

        if self.semantic is not None:
            covered = {i for m in mentions for i in range(m.first_tok, m.last_tok + 1)}
            covered |= self._modifier_tokens(text, stream)   # "severe" is not a symptom
            for m in self.semantic.match(stream, covered):
                if self._lexicon_reads(m.concept_key, m.text):
                    continue
                m.negation = self.negation.check(stream, m.first_tok, m.last_tok, m.gap)
                mentions.append(m)

        vitals = self._extract_temperature(text, stream)
        mentions = self._reconcile_fever(mentions, vitals, stream)
        self._mark_historical(text, stream, mentions)
        findings = self._aggregate(mentions)
        self._attach_modifiers(text, stream, findings)
        demographics = self._infer_demographics(text, stream)

        if fixes:
            self._restore_spans(mentions, original, original_stream, fixes)
            text, stream = original, original_stream
        present = [f for f in findings if not f.negated and not f.historical]
        negated = [f for f in findings if f.negated]
        historical = [f for f in findings if f.historical and not f.negated]
        for group in (present, negated, historical):
            group.sort(key=lambda f: f.primary.start)
        return ExtractionResult(present, negated, historical, vitals, demographics, stream)
    def _mark_historical(self, text: str, stream: TokenStream, mentions: List[Mention]) -> None:
        """Mark mentions that sit in a clause describing the past."""
        cfg = self.lex.temporality
        if not (cfg.historical or cfg.family_history or cfg.relative_history) or not mentions:
            return
        segments = self._temporal_segments(stream, cfg.scope_breakers)
        in_the_past: List[Mention] = []
        for seg_start, seg_end in segments:
            segment = text[seg_start:seg_end]
            if any(p.search(segment) for p in cfg.current):
                continue   # safety bias: a present-time cue keeps the whole clause current
            time_cue = next((m.group() for p in cfg.historical for m in p.finditer(segment)
                             if not self._dates_recent_event(segment, m.start(), m.group())), None)
            cue = time_cue or next((m.group() for p in cfg.family_history for m in p.finditer(segment)), None)
            # ConText "experiencer": a relative's past illness is history only for the diagnoses
            # people name ("my father died of a heart attack"), never for symptoms.
            relative = next((m.group() for p in cfg.relative_history for m in p.finditer(segment)), None)
            if cue is None and relative is None:
                continue
            for m in mentions:
                if m.kind == "vital" or not (seg_start <= m.start and m.end <= seg_end):
                    continue
                if cue is not None:
                    m.historical = cue
                    if time_cue is not None:
                        in_the_past.append(m)
                elif m.concept_key in cfg.relative_targets:
                    m.historical = relative
        # Lexicon 2.6: "Last week I had chest pain, now it is back." A later clause saying the problem
        # has come back makes the patient's own past findings before it current again (safety bias);
        # a relative's illness stays history.
        # Searched in the whole text: clause splitting cuts "it | is back" apart.
        back = min((m.start() for p in cfg.recurrence for m in p.finditer(text)), default=None)
        if back is not None:
            for m in in_the_past:
                if m.end <= back:
                    m.historical = None

    def _dates_recent_event(self, segment: str, cue_start: int, cue: str,
                            gap_before: int = 3, gap_after: int = 2) -> bool:
        """True if a recent time cue ("2 weeks ago") dates a birth or operation named next to it.

        In "bleeding after giving birth 2 weeks ago" (or Armenian "երկու շաբաթ առաջ
        ծննդաբերելուց հետո", time first) the cue says when the birth was, so the bleeding
        stays current. Cues in years or months keep their past-history reading.
        """
        cfg = self.lex.temporality
        if not cfg.event_anchors or not any(p.search(cue) for p in cfg.event_recent):
            return False
        before, after = segment[:cue_start], segment[cue_start + len(cue):]
        for p in cfg.event_anchors:
            if any(len(before[m.end():].split()) <= gap_before for m in p.finditer(before)):
                return True
            if any(len(after[:m.start()].split()) <= gap_after for m in p.finditer(after)):
                return True
        return False

    @staticmethod
    def _temporal_segments(stream: TokenStream, breakers: frozenset) -> List[Tuple[int, int]]:
        segments: List[Tuple[int, int]] = []
        start: Optional[int] = None
        end = 0
        for tok in stream.tokens:
            if tok.is_punct or tok.text in breakers:
                if start is not None:
                    segments.append((start, end))
                start = None
                continue
            if start is None:
                start = tok.start
            end = tok.end
        if start is not None:
            segments.append((start, end))
        return segments
    def _modifier_tokens(self, text: str, stream: TokenStream) -> Set[int]:
        out: Set[int] = set()
        for cues in self.lex.modifiers.values():
            for _, regex in cues:
                for m in regex.finditer(text):
                    first, last = stream.token_span(m.start(), m.end())
                    out.update(range(first, last + 1))
        return out

    # ------------------------------------------------------------------ typo layer (lexicon 2.6)
    def _typo_fixes(self, text: str, stream: TokenStream) -> Dict[int, str]:
        """Token index → corrected word, for corrections that make a pattern read the word.

        A correction is kept only if some pattern matches the word after it and not before, and every
        pattern that matched the word before still does (a wildcard such as "worst … ever" spanning the
        word does not count as reading it, and a word a pattern already reads is never changed). See
        app.nlp.spelling. The scans run only when some word has a candidate, which clean text rarely has.
        """
        assert self.spelling is not None
        fixes = self.spelling.corrections(stream, set())
        if not fixes:
            return {}
        fixed_text = self._apply(text, stream, fixes)
        fixed = TokenStream(fixed_text)
        if len(fixed) != len(stream):   # a correction must stay one word
            return {}
        before, after = self._pattern_hits(text, stream), self._pattern_hits(fixed_text, fixed)
        return {i: w for i, w in fixes.items()
                if before.get(i, set()) < after.get(i, set())}

    def _pattern_hits(self, text: str, stream: TokenStream) -> Dict[int, Set[int]]:
        """Token index → ids of the concept, modifier, demographic, time and temperature patterns covering it."""
        out: Dict[int, Set[int]] = {}
        regexes = [r for m in self.lex.matchers
                   for r in ((m.regex,) if isinstance(m, PhraseMatcher) else (m.regex_a, m.regex_b))]
        for pid, regex in enumerate([*regexes, *self._context_patterns]):
            for m in regex.finditer(text):
                first, last = stream.token_span(m.start(), m.end())
                for i in range(first, last + 1):
                    out.setdefault(i, set()).add(pid)
        temp_id = -1
        for t in stream.tokens:
            if any(p.match(t.text) for p in self.lex.temperature_context):
                out.setdefault(t.index, set()).add(temp_id)
        return out

    @staticmethod
    def _apply(text: str, stream: TokenStream, fixes: Dict[int, str]) -> str:
        parts, pos = [], 0
        for i in sorted(fixes):
            parts += [text[pos:stream[i].start], fixes[i]]
            pos = stream[i].end
        return "".join(parts) + text[pos:]

    @staticmethod
    def _restore_spans(mentions: List[Mention], text: str, stream: TokenStream, fixes: Dict[int, str]) -> None:
        """Point spans back at what the patient typed and say which words were read as what."""
        for m in mentions:
            if m.kind == "vital":
                continue
            m.start, m.end = stream[m.first_tok].start, stream[m.last_tok].end
            m.text = text[m.start:m.end]
            touched = [i for i in sorted(fixes) if m.first_tok <= i <= m.last_tok]
            if touched:
                read_as = ", ".join(f"{stream[i].text}→{fixes[i]}" for i in touched)
                m.matcher = f"spelling({read_as}):{m.matcher}"

    def _lexicon_reads(self, concept_key: str, phrase: str) -> bool:
        """True if the lexicon reads ``phrase`` on its own as ``concept_key``.

        The fuzzy layer only sees words no matcher took. If the lexicon reads those very words as the
        concept on their own, it saw them in the message and turned them down there on purpose, through
        the context around them: "the bleeding STOPPED", "fever unresponsive TO PARACETAMOL". The fuzzy
        layer must not overrule that (lexicon 2.7, REPORT §6.15), just as the typo layer leaves alone a
        word that a pattern rejected (app/nlp/spelling.py).
        """
        stream = TokenStream(phrase)
        return any(m.concept_key == concept_key for m in self._lexicon_mentions(phrase, stream))

    def _lexicon_mentions(self, text: str, stream: TokenStream) -> List[Mention]:
        out: List[Mention] = []
        conf = self.kb.rules.regex_confidence
        for matcher in self.lex.matchers:
            if isinstance(matcher, PhraseMatcher):
                for m in matcher.regex.finditer(text):
                    first, last = stream.token_span(m.start(), m.end())
                    out.append(Mention(matcher.concept_key, m.start(), m.end(), first, last,
                                       matcher.description, matcher.lang, "phrase", conf,
                                       text=m.group()))
            elif isinstance(matcher, ProximityMatcher):
                out.extend(self._proximity(matcher, text, stream, conf))
        return out

    @staticmethod
    def _proximity(matcher: ProximityMatcher, text: str, stream: TokenStream,
                   conf: float) -> List[Mention]:
        spans_a = [(m.start(), m.end(), *stream.token_span(m.start(), m.end()))
                   for m in matcher.regex_a.finditer(text)]
        if not spans_a:
            return []
        spans_b = [(m.start(), m.end(), *stream.token_span(m.start(), m.end()))
                   for m in matcher.regex_b.finditer(text)]
        out = []
        for a_s, a_e, a_f, a_l in spans_a:
            best = None
            for b_s, b_e, b_f, b_l in spans_b:
                if b_s < a_e and a_s < b_e:  # overlapping → same words
                    continue
                if b_f > a_l:
                    dist, gap = b_f - a_l - 1, tuple(range(a_l + 1, b_f))
                else:
                    dist, gap = a_f - b_l - 1, tuple(range(b_l + 1, a_f))
                if dist < 0 or dist > matcher.window:
                    continue
                if stream.has_boundary_between(min(a_l, b_l), max(a_f, b_f)):
                    continue
                if best is None or dist < best[0]:
                    best = (dist, gap, (b_s, b_e, b_f, b_l))
            if best:
                _, gap, (b_s, b_e, b_f, b_l) = best
                start, end = min(a_s, b_s), max(a_e, b_e)
                out.append(Mention(matcher.concept_key, start, end, min(a_f, b_f), max(a_l, b_l),
                                   matcher.description, matcher.lang, "near", conf, gap,
                                   text=text[start:end]))
        return out

    @staticmethod
    def _suppress_contained(mentions: List[Mention]) -> List[Mention]:
        phrases = [m for m in mentions if m.kind == "phrase"]
        kept = []
        for m in mentions:
            contained = any(
                p.concept_key != m.concept_key and p.start <= m.start and m.end <= p.end
                and (p.end - p.start) > (m.end - m.start)
                for p in phrases
            )
            if not contained:
                kept.append(m)
        return kept
    def _extract_temperature(self, text: str, stream: TokenStream) -> Vitals:
        best: Optional[Tuple[float, str]] = None
        for m in _TEMP_RE.finditer(text):
            raw, unit = m.group(1), (m.group(2) or "")
            value = float(raw.replace(",", "."))
            is_f = any(ch in unit for ch in "fф") or (not unit and 93 <= value <= 110)
            celsius = round((value - 32) * 5 / 9, 1) if is_f else value
            if not 34.0 <= celsius <= 43.5:
                continue
            if not unit and not self._has_temp_context(stream, stream.first_token_at(m.start())):
                continue
            if best is None or celsius > best[0]:
                best = (celsius, m.group().strip())
        return Vitals(*best) if best else Vitals()

    def _has_temp_context(self, stream: TokenStream, idx: int, window: int = 3) -> bool:
        for j in range(max(0, idx - window), min(len(stream), idx + window + 1)):
            if j == idx or stream.has_boundary_between(idx, j):
                continue
            if any(p.match(stream[j].text) for p in self.lex.temperature_context):
                return True
        return False

    def _reconcile_fever(self, mentions: List[Mention], vitals: Vitals,
                         stream: TokenStream) -> List[Mention]:
        t = vitals.temperature_c
        if t is None:
            return mentions
        fever = [m for m in mentions if m.concept_key == "fever"]
        if t >= 38.0:
            for m in fever:
                m.negation = NOT_NEGATED
            if not fever:
                mentions.append(Mention("fever", 0, 0, 0, 0, "vital:temperature", "", "vital",
                                        0.99, text=vitals.evidence or ""))
        elif t < 37.5:
            for m in fever:
                m.negation = NegationResult(True, f"measured {t} °C", "vital")
        return mentions
    def _aggregate(self, mentions: List[Mention]) -> List[Finding]:
        grouped: Dict[str, List[Mention]] = {}
        for m in mentions:
            grouped.setdefault(m.concept_key, []).append(m)
        findings = []
        for key, ms in grouped.items():
            negated = all(m.negation.negated for m in ms)
            asserted = [m for m in ms if not m.negation.negated]
            historical = bool(asserted) and all(m.historical for m in asserted)
            findings.append(Finding(self.kb.ontology.get(key), ms, negated, historical=historical))
        return findings

    def _attach_modifiers(self, text: str, stream: TokenStream, findings: Sequence[Finding]) -> None:
        if not findings:
            return
        window = self.lex.modifier_attach_window
        terminators = self.lex.negation.terminators
        for name, cues in self.lex.modifiers.items():
            targets = self.lex.modifier_targets.get(name)
            if name in self.lex.modifier_document_scoped:
                self._attach_document_modifier(name, cues, targets, text, stream, findings)
                continue
            sentence_scoped = name in self.lex.modifier_sentence_scoped
            for _, regex in cues:
                for m in regex.finditer(text):
                    mf, ml = stream.token_span(m.start(), m.end())
                    scored = []
                    for f in findings:
                        if targets is not None and f.key not in targets:
                            continue
                        for men in f.mentions:
                            if men.kind == "vital":
                                continue
                            if ml < men.first_tok:
                                lo, hi = ml, men.first_tok
                            elif mf > men.last_tok:
                                lo, hi = men.last_tok, mf
                            else:
                                scored.append((0, f))
                                continue
                            dist = hi - lo - 1
                            if sentence_scoped:
                                if dist > 2 * window or stream.has_sentence_boundary_between(lo, hi):
                                    continue
                            else:
                                if dist > window or stream.has_boundary_between(lo, hi):
                                    continue
                                if any(stream[k].text in terminators for k in range(lo + 1, hi)):
                                    continue
                            scored.append((dist, f))
                    if scored:
                        nearest = min(d for d, _ in scored)
                        for d, f in scored:
                            if d == nearest:
                                f.modifiers.add(name)
    def _attach_document_modifier(self, name: str, cues, targets: Optional[frozenset], text: str,
                                  stream: TokenStream, findings: Sequence[Finding]) -> None:
        """Risk context ("after leaving hospital", "a malaria area") applies to the whole message.

        Only a negation right next to the cue cancels it ("no malaria", «нет малярии»). A negation further
        away is ignored: wrongly keeping the risk raises urgency, wrongly dropping it could lower it.
        """
        for _, regex in cues:
            for m in regex.finditer(text):
                first, last = stream.token_span(m.start(), m.end())
                if self.negation.negated_nearby(stream, first, last):
                    continue
                for f in findings:
                    if targets is None or f.key in targets:
                        f.modifiers.add(name)

    def _infer_demographics(self, text: str, stream: TokenStream) -> InferredDemographics:
        demo = InferredDemographics()
        pats = self.lex.demographics

        def first_number(kind: str):
            for _, regex in pats.get(kind, []):
                m = regex.search(text)
                if m:
                    num = next((g for g in m.groups() if g), None)
                    if num is not None:
                        return float(num), m.group()
            return None

        for kind, divisor in (("age_weeks", 52.0), ("age_months", 12.0), ("age_years", 1.0)):
            hit = first_number(kind)
            if hit and 0 <= hit[0] / divisor <= 120:
                demo.age_years = round(hit[0] / divisor, 2)
                demo.evidence["age_years"] = hit[1]
                break
        if demo.age_years is None:
            for kind, age in (("infant", 0.5), ("elderly", 75.0)):
                m = next((r.search(text) for _, r in pats.get(kind, []) if r.search(text)), None)
                if m:
                    demo.age_years = age
                    demo.evidence["age_years"] = f"{m.group()} (≈{age:g} y)"
                    break

        for _, regex in pats.get("pregnant", []):
            m = regex.search(text)
            if not m:
                continue
            first, last = stream.token_span(m.start(), m.end())
            neg = self.negation.check(stream, first, last)
            nxt = last + 1
            if nxt < len(stream) and stream[nxt].text in _PREGNANCY_POST_NEG:
                neg = NegationResult(True, stream[nxt].text, "post")
            demo.pregnant = not neg.negated
            demo.evidence["pregnant"] = m.group()
            break

        for _, regex in pats.get("postpartum", []):
            m = regex.search(text)
            if not m:
                continue
            first, last = stream.token_span(m.start(), m.end())
            if not self.negation.check(stream, first, last).negated:
                demo.postpartum = True
                demo.evidence["postpartum"] = m.group()
                break
        return demo
