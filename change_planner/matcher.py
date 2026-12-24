"""Deterministic symbol and token matcher for plain-text planned changes.

Never invents classes/methods and never hides ambiguity:
- Returns ranked candidates with exact score, confidence label, and matching reasons.
- When no strong match exists or top candidates are too close, marks
  `is_ambiguous=True` with an explicit clarification prompt.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from change_planner.repo_service import RepositoryAnalysis

_STOP_WORDS = frozenset(
    {
        "a", "an", "add", "and", "app", "application", "around", "behavior", "bug",
        "by", "change", "class", "code", "component", "core", "feature", "file",
        "fix", "for", "from", "function", "handling", "i", "implement", "improve",
        "in", "into", "is", "it", "logic", "make", "method", "modify", "module",
        "need", "needs", "new", "of", "on", "or", "please", "project", "refactor",
        "remove", "service", "should", "some", "system", "that", "the", "this",
        "to", "update", "using", "want", "with",
    }
)
# Keep "service", "handler", "manager", etc. out of generic noise ONLY when matching alone?
# Actually keep "service" in `_RAW_IDENT_TOKENS` for CamelCase exact class matches, and
# exclude pure generic verbs/articles in token-overlap scoring!
_OVERLAP_STOP_WORDS = _STOP_WORDS | frozenset({"manager", "handler", "controller", "helper", "util", "utils"})

_WORD_RE = re.compile(r"[A-Za-z0-9_.$]+")
_CAMEL_RE = re.compile(r"[A-Z]+(?=[A-Z][a-z]|[0-9]|$)|[A-Z]?[a-z]+|[0-9]+")


@dataclass(frozen=True)
class MatchCandidate:
    """One ranked Java class matching a planned-change description."""

    qualified_name: str
    simple_name: str
    file_path: str
    is_test_class: bool
    score: float
    confidence: str  # "high", "medium", "low"
    matched_methods: tuple[str, ...]
    matched_tokens: tuple[str, ...]
    reasons: tuple[str, ...]
    is_exact_symbol_match: bool


@dataclass(frozen=True)
class MatchResult:
    """Outcome of matching a planned-change prompt against repository AST symbols."""

    query: str
    status: str  # "matched", "ambiguous", "low_confidence", "no_query_tokens"
    is_ambiguous: bool
    selected_classes: tuple[str, ...]
    selected_methods: tuple[str, ...]
    candidates: tuple[MatchCandidate, ...]
    clarification_message: str | None


def _split_camel(text: str) -> list[str]:
    parts: list[str] = []
    for piece in re.split(r"[^A-Za-z0-9]+", text):
        if not piece:
            continue
        sub = _CAMEL_RE.findall(piece)
        parts.extend(tok.lower() for tok in (sub or [piece]) if tok)
    return parts


def _extract_raw_tokens(query: str) -> list[str]:
    raw: list[str] = []
    for m in _WORD_RE.findall(query):
        tok = m.strip(".,;:!?()[]{}")
        if tok:
            raw.append(tok)
    return raw


def _confidence_label(score: float) -> str:
    if score >= 0.85:
        return "high"
    if score >= 0.60:
        return "medium"
    return "low"


def _prefix_match(q_tok: str, sym_tok: str) -> bool:
    if q_tok == sym_tok:
        return True
    shorter, longer = (q_tok, sym_tok) if len(q_tok) <= len(sym_tok) else (sym_tok, q_tok)
    return len(shorter) >= 4 and longer.startswith(shorter)


def match_planned_change(
    analysis: RepositoryAnalysis,
    query: str,
    min_confidence: float = 0.60,
    ambiguity_margin: float = 0.12,
    max_candidates: int = 8,
) -> MatchResult:
    """Deterministically rank repository classes matching a planned-change description."""
    raw_tokens = _extract_raw_tokens(query or "")
    raw_lower = {t.lower() for t in raw_tokens}
    wants_test = any(t.lower() in ("test", "tests", "junit", "spec") for t in raw_tokens)

    # Split query into informative semantic tokens (excluding stopwords)
    query_tokens: list[str] = []
    seen_qt: set[str] = set()
    for rt in raw_tokens:
        for st in _split_camel(rt):
            if len(st) >= 3 and st not in _OVERLAP_STOP_WORDS and st not in seen_qt:
                seen_qt.add(st)
                query_tokens.append(st)

    if not raw_tokens or (not query_tokens and not any("." in t for t in raw_tokens)):
        return MatchResult(
            query=query,
            status="no_query_tokens",
            is_ambiguous=True,
            selected_classes=(),
            selected_methods=(),
            candidates=(),
            clarification_message=(
                "The planned-change description did not contain specific Java class, method, "
                "or domain terms. Please specify the class or method you intend to change."
            ),
        )

    candidates: list[MatchCandidate] = []
    for f_info in analysis.parsed_files:
        file_stem = f_info.file_path.rsplit("/", 1)[-1].removesuffix(".java").lower()
        for cls in f_info.classes:
            qname = cls.qualified_name
            qname_low = qname.lower()
            simple = cls.name
            simple_low = simple.lower()
            pkg_tokens = set(_split_camel(cls.package))
            cls_tokens = [t for t in _split_camel(simple) if t not in _OVERLAP_STOP_WORDS]

            score = 0.0
            reasons: list[str] = []
            matched_tokens: set[str] = set()
            matched_methods: list[str] = []
            exact_symbol = False

            # 1. Exact qualified class name match
            if qname in raw_tokens or qname_low in raw_lower:
                score = max(score, 1.0)
                exact_symbol = True
                reasons.append(f"Exact qualified class match: `{qname}`")
            # 2. Exact simple class name match (e.g. `AuthService`)
            elif simple in raw_tokens:
                score = max(score, 0.95)
                exact_symbol = True
                reasons.append(f"Exact class name match (case-sensitive): `{simple}`")
            elif simple_low in raw_lower:
                score = max(score, 0.90)
                exact_symbol = True
                reasons.append(f"Exact class name match (case-insensitive): `{simple}`")

            # 3. Exact method name match (also catches `AuthService.verify` / `verify()`)
            # Skip constructors for bare name matches so naming the class itself does not falsely match its constructor.
            for meth in cls.methods:
                mlow = meth.name.lower()
                full_m = f"{simple}.{meth.name}".lower()
                if full_m in raw_lower or (
                    not meth.is_constructor
                    and len(meth.name) >= 3
                    and mlow in raw_lower
                    and mlow not in _STOP_WORDS
                ):
                    matched_methods.append(meth.signature_key)
                    if full_m in raw_lower:
                        score = max(score, 0.94)
                        exact_symbol = True
                        reasons.append(f"Exact class.method match: `{simple}.{meth.name}`")
                    else:
                        score = max(score, 0.82)
                        reasons.append(f"Exact method name match: `{meth.name}`")
                else:
                    mtoks = [t for t in _split_camel(meth.name) if t not in _OVERLAP_STOP_WORDS]
                    for qt in query_tokens:
                        if any(_prefix_match(qt, mt) for mt in mtoks):
                            matched_tokens.add(qt)

            # 4. File stem boost if matched via non-exact path reference
            if file_stem in raw_lower and not exact_symbol:
                score = max(score, 0.85)
                reasons.append(f"Matched Java filename stem: `{file_stem}.java`")

            # 5. Token / prefix overlap on class name and package
            cls_exact_hits = [qt for qt in query_tokens if qt in cls_tokens]
            cls_prefix_hits = [
                qt for qt in query_tokens
                if qt not in cls_exact_hits and any(_prefix_match(qt, ct) for ct in cls_tokens)
            ]
            pkg_hits = [qt for qt in query_tokens if qt in pkg_tokens]

            for tok in (*cls_exact_hits, *cls_prefix_hits, *pkg_hits):
                matched_tokens.add(tok)

            if not exact_symbol and not matched_methods:
                overlap_score = 0.0
                if cls_exact_hits:
                    frac = len(cls_exact_hits) / max(len(cls_tokens), 1)
                    overlap_score += 0.35 + 0.30 * frac
                    reasons.append(f"Class name token match: {sorted(cls_exact_hits)}")
                if cls_prefix_hits:
                    overlap_score += 0.22 * min(len(cls_prefix_hits), 2)
                    reasons.append(f"Class name prefix match (inferred): {sorted(cls_prefix_hits)}")
                if pkg_hits:
                    overlap_score += 0.12 * min(len(pkg_hits), 2)
                    reasons.append(f"Package token match: {sorted(pkg_hits)}")
                if matched_tokens and not (cls_exact_hits or cls_prefix_hits or pkg_hits):
                    overlap_score += 0.18 * min(len(matched_tokens), 2)
                    reasons.append(f"Method token overlap (inferred): {sorted(matched_tokens)}")
                score = max(score, min(overlap_score, 0.78))
            elif cls_exact_hits or cls_prefix_hits:
                # Small deterministic tie-breaker boost when class tokens also support exact method hit
                score = min(1.0, score + 0.03 * min(len(cls_exact_hits) + len(cls_prefix_hits), 2))
                if cls_exact_hits:
                    reasons.append(f"Supporting class token match: {sorted(cls_exact_hits)}")
                if cls_prefix_hits:
                    reasons.append(f"Supporting class prefix match: {sorted(cls_prefix_hits)}")

            if score <= 0.0:
                continue

            # Keep tests visible, but do not let `AuthServiceTest` tie with `AuthService`
            if cls.is_test_class and not wants_test:
                score = max(0.01, score - 0.20)
                reasons.append("Test class penalty applied because query did not request editing tests")

            score = round(min(max(score, 0.0), 1.0), 4)
            candidates.append(
                MatchCandidate(
                    qualified_name=qname,
                    simple_name=simple,
                    file_path=f_info.file_path,
                    is_test_class=cls.is_test_class,
                    score=score,
                    confidence=_confidence_label(score),
                    matched_methods=tuple(sorted(set(matched_methods))),
                    matched_tokens=tuple(sorted(matched_tokens)),
                    reasons=tuple(reasons),
                    is_exact_symbol_match=exact_symbol,
                )
            )

    candidates.sort(key=lambda c: (-c.score, c.is_test_class, c.qualified_name))
    top_candidates = tuple(candidates[:max_candidates])

    if not top_candidates or top_candidates[0].score < min_confidence:
        hint = (
            " Top weak candidates: " + ", ".join(f"`{c.simple_name}` ({c.score:.2f})" for c in top_candidates[:3])
            if top_candidates
            else ""
        )
        return MatchResult(
            query=query,
            status="low_confidence",
            is_ambiguous=True,
            selected_classes=(),
            selected_methods=(),
            candidates=top_candidates,
            clarification_message=(
                "No Java class or method matched strongly enough to analyze safely. "
                "Please name the target class or method explicitly." + hint
            ),
        )

    # Multi-target explicit mentions: if user explicitly named multiple exact classes, select them all
    exact_hits = [
        c for c in top_candidates
        if c.is_exact_symbol_match and c.score >= min_confidence and (wants_test or not c.is_test_class)
    ]
    if len(exact_hits) >= 2:
        sel_cls = tuple(sorted({c.qualified_name for c in exact_hits}))
        sel_m = tuple(sorted({m for c in exact_hits for m in c.matched_methods}))
        return MatchResult(
            query=query,
            status="matched",
            is_ambiguous=False,
            selected_classes=sel_cls,
            selected_methods=sel_m,
            candidates=top_candidates,
            clarification_message=None,
        )

    # Check ambiguity between #1 and #2 when #1 is not a unique exact symbol hit
    if (
        len(top_candidates) >= 2
        and top_candidates[1].score >= min_confidence
        and not (top_candidates[0].is_exact_symbol_match and not top_candidates[1].is_exact_symbol_match)
        and (top_candidates[0].score - top_candidates[1].score) < ambiguity_margin
    ):
        options = ", ".join(
            f"`{c.qualified_name}` ({c.score:.2f})"
            for c in top_candidates[:3]
            if c.score >= min_confidence - ambiguity_margin
        )
        return MatchResult(
            query=query,
            status="ambiguous",
            is_ambiguous=True,
            selected_classes=(),
            selected_methods=(),
            candidates=top_candidates,
            clarification_message=(
                f"Planned change is ambiguous between multiple close matches ({options}). "
                "Please specify or select the intended target class."
            ),
        )

    chosen = top_candidates[0]
    return MatchResult(
        query=query,
        status="matched",
        is_ambiguous=False,
        selected_classes=(chosen.qualified_name,),
        selected_methods=chosen.matched_methods,
        candidates=top_candidates,
        clarification_message=None,
    )

