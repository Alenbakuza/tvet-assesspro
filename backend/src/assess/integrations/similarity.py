"""Similarity checks (FR-AP-IV-06): the in-house n-gram check, also the fallback when the licensed
provider is unavailable (section 7.4)."""
from __future__ import annotations

import re
from dataclasses import dataclass

_WORD = re.compile(r"[a-z0-9']+")


def tokens(textv: str) -> list[str]:
    return _WORD.findall(textv.lower())


def shingles(words: list[str], n: int = 5) -> set[tuple[str, ...]]:
    return {tuple(words[i:i + n]) for i in range(max(0, len(words) - n + 1))}


@dataclass
class Match:
    score_pct: float
    spans_a: list[list[int]]
    spans_b: list[list[int]]


def _spans(words: list[str], common: set[tuple[str, ...]], n: int) -> list[list[int]]:
    """Word index ranges in `words` covered by common shingles, merged."""
    covered = [False] * len(words)
    for i in range(max(0, len(words) - n + 1)):
        if tuple(words[i:i + n]) in common:
            for j in range(i, i + n):
                covered[j] = True
    spans, start = [], None
    for i, c in enumerate(covered + [False]):
        if c and start is None:
            start = i
        elif not c and start is not None:
            spans.append([start, i])
            start = None
    return spans


def common_phrasing(texts: list[str], n: int = 5, share: float = 0.3) -> set[tuple[str, ...]]:
    """Shingles found in more than `share` of the answers (and in at least three): wording that the
    question invites, such as a salutation or a phrase from the stem. Excluded from pair scores so that
    only wording shared by a few candidates counts."""
    from collections import Counter

    df: Counter[tuple[str, ...]] = Counter()
    for t in texts:
        df.update(shingles(tokens(t), n))
    limit = max(3, int(len(texts) * share))
    return {g for g, c in df.items() if c >= limit}


def compare(a: str, b: str, n: int = 5, ignore: set[tuple[str, ...]] | None = None) -> Match:
    wa, wb = tokens(a), tokens(b)
    sa, sb = shingles(wa, n), shingles(wb, n)
    if ignore:
        sa, sb = sa - ignore, sb - ignore
    if not sa or not sb:
        return Match(0.0, [], [])
    common = sa & sb
    # Containment of the shorter answer in the longer one, as a percentage.
    score = 100.0 * len(common) / min(len(sa), len(sb))
    return Match(round(score, 2), _spans(wa, common, n), _spans(wb, common, n))
